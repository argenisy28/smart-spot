# Receiving parking occupancy reports from the ESP32

**Implementation report · 15 December 2026 · `feature/device-reports`**

PR #13 added the database tables and seeded the prototype board, `GW-01`, with four parking spaces. This change connects those records to **`POST /api/v1/devices/reports`**. An authenticated board can now update all its spaces in one request. If any reading fails validation, the previous occupancy and communication timestamps remain intact.

## What changed

| File | Change | Why it matters |
| --- | --- | --- |
| [app/main.py](../backend/app/main.py) | Registered the device router under the existing `/api/v1` prefix. | The board can reach the endpoint at the URL defined in the [API contract](contract/openapi.yaml). |
| [app/device_reports.py](../backend/app/device_reports.py) | Added request and response models, device authentication, assignment checks and a single database commit. | The backend updates only the reported spaces in a single transaction. |
| [tests/test_device_reports.py](../backend/tests/test_device_reports.py) | Added 14 test cases using simulated HTTP requests and an isolated SQLite database. | Tests check both the HTTP response and the stored values after acceptance or rejection. |
| [Backend README](../backend/README.md) | Documented the header, reporting interval and four-space payload. | The firmware developer has a working request format for the seeded board. |

The implementation reuses the existing device and space models. It requires no database migration. Firmware and frontend code are unchanged.

## A report from the prototype board

The board should send valid readings for its assigned spaces whenever occupancy changes and at least every five seconds. The following example shows a car arriving at A-01 while A-04 remains occupied. The key is a placeholder.

```http
POST /api/v1/devices/reports HTTP/1.1
Content-Type: application/json
X-Device-Key: <device-key>

{
  "device_id": "GW-01",
  "readings": [
    {"space_id": "A-01", "state": "occupied", "distance_cm": 12.5},
    {"space_id": "A-02", "state": "vacant"},
    {"space_id": "A-03", "state": "vacant"},
    {"space_id": "A-04", "state": "occupied"}
  ]
}
```

The backend validates the request body, then looks up the device and checks that it is active. It hashes the supplied key and compares it with the stored hash. It requires at least one reading and rejects duplicates and unassigned spaces. The assignment comes from the database, so the same endpoint can handle boards with different numbers of spaces.

After validation, the server records one UTC timestamp and commits all updates together. An illustrative HTTP 200 response follows.

```json
{
  "accepted": true,
  "received_at": "2026-12-15T18:30:00Z",
  "readings_applied": 4
}
```

| Database field | Before this example | After acceptance |
| --- | --- | --- |
| `spaces.occupancy_state` for A-01 | `vacant` | `occupied` |
| `spaces.occupancy_state` for A-02, A-03 and A-04 | `vacant`, `vacant`, `occupied` | Unchanged |
| `spaces.last_valid_report_at` for all four spaces | 18:29:55 UTC | 18:30:00 UTC |
| `devices.last_seen_at` for GW-01 | 18:29:55 UTC | 18:30:00 UTC |

`readings_applied` counts all accepted readings, including unchanged states. A repeated report therefore refreshes the timestamps even when no cars move. The backend keeps the latest state only. It validates optional numeric `distance_cm` values without storing them.

If the A-03 sensor fails, the board omits A-03. The server accepts the other three readings and returns HTTP 200 with `readings_applied` set to 3. A-03 retains its previous state and timestamp, allowing it to time out independently while the gateway stays online.

## What happens when a report fails

| HTTP status | Error code | Trigger |
| --- | --- | --- |
| 400 | `validation_error` | Malformed JSON, missing fields, empty readings, duplicate spaces, or invalid distance |
| 400 | `unsupported_state` | A state outside `occupied` and `vacant` |
| 401 | `device_unauthorized` | Missing or incorrect key, unknown device, or inactive device |
| 422 | `space_not_assigned` | A space outside the board’s assignment |

For example, replacing A-04 with B-01 would return HTTP 422. The backend checks the entire assignment before writing, so A-01 would stay vacant and both timestamps would remain at 18:29:55 UTC. This prevents an invalid report from making old readings appear fresh.

## Verification and remaining work

**All 30 backend tests passed on SQLite**, including the 14 new device-report cases. The new tests cover full and partial reports, repeated heartbeats, malformed bodies, authorization failures and rejected batches. The rejection tests first save a valid snapshot, then submit a changed reading alongside an invalid one and verify that the original snapshot survives.

The generated FastAPI schema also lists the device key requirement and HTTP 200, 400, 401 and 422 responses.

A simulated four-space report returned HTTP 200 on MySQL 8.4. All four states persisted and MySQL rounded the timestamp to whole seconds. Partial reports were tested on SQLite. Concurrent MySQL updates and physical ESP32 integration remain unverified.
