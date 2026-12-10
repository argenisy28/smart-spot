// Host test: compile with a C++ compiler; no ESP32 or network required.
#include "ReportingSchedule.h"
#include <assert.h>
#include <stdio.h>

// Deterministic synthetic times exercise policy without sleeping or contacting a server.
int main() {
    // Startup sends immediately, then unchanged occupancy waits four seconds from send start.
    ReportingSchedule schedule;
    assert(schedule.due(100, 4));
    schedule.started(100);
    schedule.finished(200, 4, true, 200);
    assert(!schedule.due(4099, 4));
    assert(schedule.due(4100, 4));
    // New state received while revision 4 was in flight remains pending.
    assert(schedule.due(201, 5));
    schedule.started(201);
    // A failed slow request starts its retry clock at completion, not at send start.
    schedule.finished(2201, 5, false, -1);
    assert(!schedule.due(3200, 6));
    assert(schedule.due(3201, 6));
    schedule.started(3201);
    // A second transient failure doubles backoff; newer revisions cannot bypass it.
    schedule.finished(3300, 6, false, 503);
    assert(!schedule.due(5299, 7));
    assert(schedule.due(5300, 7));
    schedule.started(5300);
    // An authentication/configuration rejection waits 30 seconds before another attempt.
    schedule.finished(5400, 7, false, 401);
    assert(!schedule.due(35399, 8));
    assert(schedule.due(35400, 8));
    // Reconnection bypasses the old delay; successful delivery restores periodic cadence.
    schedule.reconnected();
    assert(schedule.due(5500, 8));
    schedule.started(5500);
    schedule.finished(5600, 8, true, 200);
    assert(!schedule.due(5601, 8));
    assert(schedule.due(9500, 8));

    // The 32-bit clock wraps between send and next deadline; unsigned elapsed time still works.
    ReportingSchedule wrap;
    wrap.started(UINT32_MAX - 999);
    wrap.finished(UINT32_MAX - 900, 12, true, 200);
    assert(!wrap.due(2999, 12));
    assert(wrap.due(3000, 12));
    puts("Reporting scheduler checks passed (periodic, in-flight updates, backoff, reconnect, rollover).");
}
