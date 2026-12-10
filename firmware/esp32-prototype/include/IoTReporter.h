#pragma once

#include <Arduino.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/task.h>

// Application-lifetime object. Call begin/setSpotState only from Arduino's task.
// Network objects and JSON allocation belong exclusively to the worker task.
class IoTReporter {
public:
    // Confirmed sensor classifications; Error is serialized as the backend extension "error".
    enum class State : uint8_t { Vacant, Occupied, Error };
    // This prototype reports one complete snapshot of four configured parking spaces.
    static constexpr size_t SpotCount = 4;
    // Borrowed configuration strings: literals or other application-lifetime storage.
    struct Config {
        // Wi-Fi network name and password (an empty password permits an open network).
        const char* ssid;
        const char* password;
        const char* baseUrl; // Includes /api/v1; no trailing slash.
        // Registered API identity, such as GW-01, rather than the physical display name.
        const char* deviceId;
        // Backend-issued credential sent only in the X-Device-Key request header.
        const char* deviceKey;
        // Array index 0 maps firmware spot 1 to its registered backend parking space.
        const char* spaceIds[SpotCount];
        const char* rootCa = nullptr; // Required for HTTPS (PEM certificate).
    };
    // Last completed attempt, copied safely from the worker; not live Wi-Fi status.
    struct Status {
        int httpStatus = 0; // Negative: transport failure; zero: no request yet.
        // True only when the last response passed the acknowledgment checks.
        bool accepted = false;
        // Boot-relative millis() timestamp; zero until success, and subject to rollover.
        uint32_t lastAcceptedMs = 0;
        // Counts worker attempts, including local serialization/transport failures.
        uint32_t attempts = 0;
    };

    // Config strings must remain valid for the lifetime of this object.
    // Returns false for invalid configuration, duplicate startup, or allocation failure.
    bool begin(const Config& config);
    // Fixed-size queue overwrite: never waits for HTTP or Wi-Fi.
    // Accepts IDs 1-4; suppresses unchanged states and rejects calls before begin succeeds.
    bool setSpotState(int spotId, State state);
    // Non-consuming, zero-wait status read. False means no status queue is available.
    bool getStatus(Status& status) const;
    IoTReporter() = default;
    // A task owns this instance address, so copying the instance would invalidate ownership.
    IoTReporter(const IoTReporter&) = delete;
    IoTReporter& operator=(const IoTReporter&) = delete;

private:
    // Fixed-size value copied across cores; no shared sensor pointers or heap buffers.
    struct Snapshot {
        // Default enum values are placeholders until their initialized bits are set.
        State states[SpotCount] = {};
        // One bit per spot; even a confirmed Error counts as initialized.
        uint8_t initialized = 0;
        // Incremented on each first confirmation/change to detect newer pending snapshots.
        uint32_t revision = 0;
    };
    Config config_{};
    Snapshot local_{}; // Producer-only; worker receives a copy.
    // One-entry mailboxes: newest occupancy toward worker, latest result toward caller.
    QueueHandle_t snapshots_ = nullptr;
    QueueHandle_t statuses_ = nullptr;
    // Worker handle also marks successful startup; this application does not stop the task.
    TaskHandle_t task_ = nullptr;
    // FreeRTOS callback adapter; run/post execute exclusively on the network worker.
    static void taskEntry(void* instance);
    void run();
    // Returns validated acceptance; httpStatus also carries HTTP or local/transport failure.
    bool post(const Snapshot& snapshot, int& httpStatus);
};
