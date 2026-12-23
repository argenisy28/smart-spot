#pragma once
#include <stdint.h>

// Pure scheduling policy, shared by the worker and host-side tests.
class ReportingSchedule {
public:
    // A restored connection sends current occupancy promptly, bypassing old retry delays.
    void reconnected() { reconnect_ = true; retryMs_ = 0; }
    // Caller separately checks Wi-Fi and snapshot readiness before consulting this policy.
    bool due(uint32_t now, uint32_t revision) const {
        // Unsigned subtraction preserves elapsed-time comparisons across millis() rollover.
        const uint32_t elapsed = now - lastAttempt_;
        // Backoff gates changes too, preventing a noisy sensor from hammering a failing API.
        if (retryMs_ && elapsed < retryMs_) return false;
        // Four seconds leaves normal scheduling margin below the API five-second interval.
        return reconnect_ || revision != acknowledged_ || !attempted_ || elapsed >= 4000;
    }
    // Successful periodic cadence is measured from request start, not response completion.
    void started(uint32_t now) { lastAttempt_ = now; attempted_ = true; }
    // revision belongs to the transmitted snapshot, never to a newer queued change.
    void finished(uint32_t now, uint32_t revision, bool accepted, int code) {
        if (accepted) {
            // Only acknowledge the sent revision so in-flight changes remain due.
            acknowledged_ = revision;
            retryMs_ = 0;
            reconnect_ = false;
        } else {
            // Retry a missing route promptly. Other 4xx errors may need operator action.
            if (code == 404) retryMs_ = 4000;
            else if (code >= 400 && code < 500) retryMs_ = 30000;
            else if (!retryMs_) retryMs_ = 1000;
            else retryMs_ = retryMs_ >= 2500 ? 5000 : retryMs_ * 2;
            lastAttempt_ = now; // Retry delay begins after request completion.
        }
    }
private:
    // Timing anchor: request start after success, completion after a failed attempt.
    uint32_t lastAttempt_ = 0;
    // Last accepted snapshot revision; failures never advance it.
    uint32_t acknowledged_ = 0;
    // Zero permits immediate changes; a nonzero value gates the next attempt.
    uint32_t retryMs_ = 0;
    // Explicit flags distinguish startup/reconnection from ordinary periodic reporting.
    bool attempted_ = false;
    bool reconnect_ = true;
};
