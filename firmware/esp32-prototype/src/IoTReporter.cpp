#include "IoTReporter.h"
#include "ReportingSchedule.h"

#include <HTTPClient.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <algorithm>
#include <cJSON.h>
#include <cstring>

// Private transport helpers; none of these routines run in the sensor callback.
namespace {
// Manual reconnect supplements the Wi-Fi stack automatic reconnect policy.
constexpr uint32_t ReconnectIntervalMs = 10000;
// Per-operation connect/read limits, not a total deadline for DNS/TLS/HTTP.
constexpr uint16_t HttpTimeoutMs = 2000;
// Readiness mask: all four sensors must have supplied a confirmed classification.
constexpr uint8_t AllSpots = (1U << IoTReporter::SpotCount) - 1;

// Bound memory even if a server returns a large/chunked error page.
class ResponseBuffer : public Stream {
public:
    // Reserve the last byte for a terminator so cJSON can safely parse the response.
    char data[2048] = {};
    size_t used = 0;
    bool overflow = false;
    // Both Print write interfaces use the same bounded append implementation.
    size_t write(uint8_t value) override { return write(&value, 1); }
    size_t write(const uint8_t* bytes, size_t length) override {
        // Reject an oversized write rather than truncating JSON and accepting partial data.
        if (length > sizeof(data) - 1 - used) {
            overflow = true;
            return 0;
        }
        memcpy(data + used, bytes, length);
        used += length;
        data[used] = '\0';
        return length;
    }
    // This Stream is a write-only HTTP sink; read methods intentionally return no data.
    int available() override { return 0; }
    int read() override { return -1; }
    int peek() override { return -1; }
    void flush() override {}
};

// Test configuration/response strings without dereferencing a null pointer.
bool present(const char* value) { return value && value[0]; }
}

// Validate locally, allocate mailboxes, then launch the application-lifetime worker.
bool IoTReporter::begin(const Config& config) {
    // Never launch a second worker against the same configuration and queue handles.
    if (task_) return false;
    if (!present(config.ssid) || !config.password || !present(config.baseUrl) ||
        !present(config.deviceId) || !present(config.deviceKey)) return false;
    // HTTPS must have an explicit trust root; insecure certificate bypass is not used.
    const bool https = strncmp(config.baseUrl, "https://", 8) == 0;
    if (!https && strncmp(config.baseUrl, "http://", 7) != 0) return false;
    if (https && !present(config.rootCa)) return false;
    // Duplicate assignments could report contradictory readings for one backend space.
    for (size_t i = 0; i < SpotCount; ++i) {
        if (!present(config.spaceIds[i])) return false;
        for (size_t j = 0; j < i; ++j)
            if (strcmp(config.spaceIds[i], config.spaceIds[j]) == 0) return false;
    }
    // Copy pointer values only; the caller must retain the pointed-to string storage.
    config_ = config;
    // Queue overwrite is valid for length-one queues and never waits for free capacity.
    snapshots_ = xQueueCreate(1, sizeof(Snapshot));
    statuses_ = xQueueCreate(1, sizeof(Status));
    if (snapshots_ && statuses_) {
        // Make diagnostics readable even before the first network request completes.
        Status initial;
        xQueueOverwrite(statuses_, &initial);
        // ESP32-S3 Arduino loop runs on core 1; network worker on core 0.
        // No worker-held mutex or network operation is used by the producer.
        if (xTaskCreatePinnedToCore(taskEntry, "iot-reporter", 12288, this,
                                    1, &task_, 0) == pdPASS) return true;
    }
    // Roll back partial startup; main can keep sensing when reporting cannot start.
    if (snapshots_) vQueueDelete(snapshots_);
    if (statuses_) vQueueDelete(statuses_);
    snapshots_ = nullptr;
    statuses_ = nullptr;
    task_ = nullptr;
    return false;
}

// Arduino-task producer: bounded state update and value-copy only, with no network I/O.
bool IoTReporter::setSpotState(int spotId, State state) {
    if (!snapshots_ || spotId < 1 || spotId > static_cast<int>(SpotCount) ||
        (state != State::Vacant && state != State::Occupied && state != State::Error))
        return false;
    // Convert public one-based spot numbering to the fixed snapshot array index.
    const size_t index = spotId - 1;
    const uint8_t bit = 1U << index;
    // Repeated confirmations do not create duplicate change-triggered reports.
    if ((local_.initialized & bit) && local_.states[index] == state) return true;
    local_.states[index] = state;
    local_.initialized |= bit;
    ++local_.revision;
    // Replace pending old data during outages; this is current state, not an event log.
    return xQueueOverwrite(snapshots_, &local_) == pdPASS;
}

// Queue peek copies a coherent result without consuming it or waiting for the worker.
bool IoTReporter::getStatus(Status& status) const {
    return statuses_ && xQueuePeek(statuses_, &status, 0) == pdPASS;
}

// FreeRTOS requires a static function; recover the owning object from its task argument.
void IoTReporter::taskEntry(void* instance) {
    static_cast<IoTReporter*>(instance)->run();
}

// Dedicated worker loop: all potentially blocking network work stays on this task.
void IoTReporter::run() {
    // Avoid saving credentials to flash on every connection attempt.
    WiFi.persistent(false);
    // Join the configured access point as a station; this firmware does not host an AP.
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.begin(config_.ssid, config_.password);
    uint32_t lastConnect = millis();
    ReportingSchedule schedule;
    bool wasConnected = false;
    Snapshot latest;
    Status status;
    for (;;) {
        // Overwrite queue coalesces updates during an outage/slow request.
        // An acknowledgment never clears the queue or a newer revision.
        // A 20 ms worker-only wait yields CPU time; on timeout latest retains its value.
        xQueueReceive(snapshots_, &latest, pdMS_TO_TICKS(20));
        const uint32_t now = millis();
        const bool connected = WiFi.status() == WL_CONNECTED;
        if (!connected) {
            wasConnected = false;
            // Sensing continues while disconnected; attempt reconnection at bounded cadence.
            if (uint32_t(now - lastConnect) >= ReconnectIntervalMs) {
                WiFi.reconnect();
                lastConnect = now;
            }
            continue;
        }
        // Detect an observed offline-to-online transition and request a fresh report.
        if (!wasConnected) {
            schedule.reconnected();
            wasConnected = true;
        }
        // Wait for all startup classifications, then require at least one valid reading.
        if (latest.initialized != AllSpots) continue;
        if (std::all_of(latest.states, latest.states + SpotCount,
                        [](State state) { return state == State::Error; })) continue;
        if (!schedule.due(now, latest.revision)) continue;
        schedule.started(now);
        ++status.attempts;
        // POST may block this worker, but the producer can continue overwriting its queue.
        status.accepted = post(latest, status.httpStatus);
        // Failed attempts do not move the last-success timestamp forward.
        if (status.accepted) {
            status.lastAcceptedMs = millis();
        }
        // Acknowledge only this local snapshot; leave newer queued snapshots untouched.
        schedule.finished(millis(), latest.revision, status.accepted, status.httpStatus);
        xQueueOverwrite(statuses_, &status);
    }
}

// Serialize one immutable snapshot, send it, and validate the complete acknowledgment.
bool IoTReporter::post(const Snapshot& snapshot, int& httpStatus) {
    // Local allocation/setup failures share the negative failure category with transport errors.
    httpStatus = -1;
    // cJSON performs string escaping; never concatenate credentials/identifiers into JSON.
    cJSON* root = cJSON_CreateObject();
    if (!root) return false;
    cJSON* readings = cJSON_AddArrayToObject(root, "readings");
    bool valid = readings && cJSON_AddStringToObject(root, "device_id", config_.deviceId);
    int readingCount = 0;
    for (size_t i = 0; valid && i < SpotCount; ++i) {
        if (snapshot.states[i] == State::Error) continue;
        cJSON* reading = cJSON_CreateObject();
        if (!reading) { valid = false; break; }
        // Attaching transfers ownership to root, which frees all child readings on cleanup.
        cJSON_AddItemToArray(readings, reading);
        valid = cJSON_AddStringToObject(reading, "space_id", config_.spaceIds[i]) &&
                cJSON_AddStringToObject(reading, "state",
                    snapshot.states[i] == State::Occupied ? "occupied" : "vacant");
        ++readingCount;
    }
    // Do not send a partially built report after an allocation failure.
    char* payload = valid ? cJSON_PrintUnformatted(root) : nullptr;
    // Serialized payload has separate ownership and survives deletion of the JSON tree.
    cJSON_Delete(root);
    if (!payload) return false;

    // Clients outlive HTTPClient and are accessed only by this worker.
    WiFiClient plain;
    WiFiClientSecure secure;
    HTTPClient http;
    // Normalize only trailing slashes; the configured base already includes /api/v1.
    String url(config_.baseUrl);
    while (url.endsWith("/")) url.remove(url.length() - 1);
    url += "/devices/reports";
    const bool tls = url.startsWith("https://");
    if (tls) {
        // Validate server identity with the configured CA; deployment must set a valid clock.
        secure.setCACert(config_.rootCa);
        // TLS handshake timeout is in seconds, unlike the HTTP millisecond settings.
        secure.setHandshakeTimeout(5);
    }
    bool begun = tls ? http.begin(secure, url) : http.begin(plain, url);
    if (!begun) { cJSON_free(payload); return false; }
    // Limits and disabled reuse keep recovery manageable after a broken connection.
    http.setConnectTimeout(HttpTimeoutMs);
    http.setTimeout(HttpTimeoutMs);
    http.setReuse(false);
    // Never forward the device credential automatically to a redirected destination.
    http.setFollowRedirects(HTTPC_DISABLE_FOLLOW_REDIRECTS);
    http.addHeader("Content-Type", "application/json");
    http.addHeader("Accept", "application/json");
    // Device authentication replaces user JWT authentication for this endpoint.
    http.addHeader("X-Device-Key", config_.deviceKey);
    // Synchronous by design inside the worker; the sensor/OLED task never calls POST.
    httpStatus = http.POST(reinterpret_cast<uint8_t*>(payload), strlen(payload));
    // POST has consumed the serialized request; release its heap buffer before reading JSON.
    cJSON_free(payload);

    bool accepted = false;
    // An HTTP connection or an arbitrary 2xx code alone is not contract acceptance.
    if (httpStatus == 200) {
        ResponseBuffer response;
        // Unknown length (-1) is permitted; the bounded sink also protects chunked responses.
        if (http.getSize() < static_cast<int>(sizeof(response.data)) &&
            http.writeToStream(&response) >= 0 && !response.overflow) {
            cJSON* result = cJSON_Parse(response.data);
            if (result) {
                const cJSON* ok = cJSON_GetObjectItemCaseSensitive(result, "accepted");
                const cJSON* count = cJSON_GetObjectItemCaseSensitive(result, "readings_applied");
                const cJSON* time = cJSON_GetObjectItemCaseSensitive(result, "received_at");
                // Require a true boolean and all sent readings applied; timestamp syntax is
                // not fully checked here, but the received_at string must be present/nonempty.
                accepted = cJSON_IsTrue(ok) && cJSON_IsNumber(count) &&
                    count->valuedouble == readingCount && cJSON_IsString(time) &&
                    present(time->valuestring);
                cJSON_Delete(result);
            }
        }
    }
    // Close transport resources on both accepted and rejected completed requests.
    http.end();
    return accepted;
}
