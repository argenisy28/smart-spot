# SMART SPOT — IoT PROTOTYPE SPECIFICATIONS
Prepared by: Felix X. Pagan Gonzalez

One ESP32-S3 monitors four parking spaces. It updates the LEDs and OLED
locally and sends confirmed occupancy readings to the backend through the
[Smart Spot API](../../docs/contract/openapi.yaml) (FR-09 to FR-11, FR-41).

## HARDWARE

- 1 ESP32-S3-DevKitC-1 with ESP32-S3-WROOM-2
- 4 HC-SR04 ultrasonic sensors, one per spot, powered from the ESP32 board's 5 V pin
- 4 green LEDs and 4 red LEDs, each with one 330 ohm series resistor
- 4 ECHO voltage dividers, each with one 1 kΩ and one 2 kΩ resistor
- 1 monochrome SSD1306 OLED, 128 × 64, I2C address 0x3C, 3.3 V supply

Use a common ground. For a standard 5 V ECHO signal, place 1 kΩ
between ECHO and the GPIO junction and 2 kΩ from that junction to GND.
Verify the controller power input, LED part numbers, and resistor power
ratings for the installed hardware.

## IoT DEVICE NAMING

Use `[Location]-[Name]-[Number]` for IoT device names.

- `Location`: `PROTO` for the prototype.
- `Name`: `GW` for the ESP32-S3 gateway, `SM` for a sensor module,
  and `DM` for the display.
- `Number`: two digits for gateways and displays, and three digits for
  sensor modules, preserving leading zeros.

The default, unassigned names are `PROTO-GW-00`, `PROTO-SM-000`, and
`PROTO-DM-00`. Replace the zero suffix when assigning a unit.
The assigned prototype gateway is `PROTO-GW-01`; the four configured
sensor modules are `PROTO-SM-001` through `PROTO-SM-004`, as listed below.

These names document the spreadsheet convention. Firmware spot numbers
and API identifiers are separate mappings; this specification does not
change the firmware or API contract.

## GPIO ASSIGNMENTS

Use GPIO labels printed on the board.

| Spot (sensor ID) | TRIG | ECHO | Green LED | Red LED |
| --- | --- | --- | --- | --- |
| 1 (PROTO-SM-001) | 5 | 6 | 7 | 15 |
| 2 (PROTO-SM-002) | 16 | 17 | 18 | 8 |
| 3 (PROTO-SM-003) | 40 | 39 | 21 | 20 |
| 4 (PROTO-SM-004) | 1 | 2 | 42 | 41 |

OLED SDA = GPIO 12. OLED SCL = GPIO 13.
Spot 3 uses GPIO 20 for red, so leave the native USB connector unused.
Use the board connector labeled UART for uploads and Serial.

## FIRMWARE AND DISPLAY

Valid distance at or below 10 cm is OCCUPIED. A greater valid distance
is FREE. A missing ECHO pulse is classified as ERROR.
Two consecutive matching classifications confirm a status. Two consecutive
missed echoes confirm `ERROR`. While readings disagree, the spot stays in
`CHECKING` at startup or retains its last confirmed status during operation.
Sensors are scanned sequentially with 60 ms after each measurement.
TRIG starts LOW for 2 µs and pulses HIGH for 10 µs.
ECHO timeout is 30,000 µs. Serial runs at 115,200 baud and reports the
first confirmed status and subsequent status changes.

The OLED shows all four spots on one "Spot Status" screen.

| Status | OLED | LEDs |
| --- | --- | --- |
| FREE | Plain number | Green on |
| OCCUPIED | Dark number in a lit rectangle | Red on |
| ERROR | Number toggles visibility about every 500 ms | Both off |
| CHECKING | Dash until the first confirmed status | Both off |

If the OLED fails initialization, sensing, LEDs, and Serial continue.

## PIN AVAILABILITY REFERENCE — DEVKITC-1 WITH WROOM-2

| GPIO | Use and restrictions |
| --- | --- |
| GPIO 1–2, 4–18, 21 | General-purpose 3.3 V digital I/O. Check assignments. |
| GPIO 39–42 | 3.3 V digital I/O if external JTAG is unused. |
| GPIO 35–37 | Reserved for WROOM-2 flash/PSRAM. Do not connect. |
| GPIO 47–48 | 1.8 V digital I/O on WROOM-2. Avoid for direct connection to this prototype's LEDs and sensors. |
| GPIO 19–20 | Native USB D−/D+. Available as GPIO only when native USB is unused. |
| GPIO 43–44 | UART TX/RX through the USB-to-UART bridge. Keep free for uploads and Serial. |
| GPIO 38 | Drives the onboard RGB LED on DevKitC-1 v1.1. |
| GPIO 0, 3, 45, 46 | Strapping pins sampled at reset. Avoid external loads that could change their startup levels. |

## OCCUPANCY REPORTING

### Startup and sensor faults

At startup, [`IoTReporter::run()`](src/IoTReporter.cpp) waits for all four
spots to have a confirmed status. A confirmed `ERROR` counts toward this
check. A spot still in `CHECKING` delays the first report.

| Confirmed status | Entry in `readings` |
| --- | --- |
| `FREE` | Include the space with `"state": "vacant"` |
| `OCCUPIED` | Include the space with `"state": "occupied"` |
| `ERROR` | Omit the entire entry for this space |

With one to three confirmed faults, the gateway continues reporting the
remaining spaces. If all four sensors report `ERROR`, the gateway skips
the request until at least one sensor confirms `FREE` or `OCCUPIED`.

The [backend](../../backend/app/device_reports.py) updates only the spaces
in an accepted report. An omitted space keeps its last state and timestamp.
The [space status service](../../backend/app/services/space_status.py)
marks that space outdated and unavailable when it has no valid report or
its last valid report is older than the configured timeout (15 seconds by
default, FR-14). A new accepted reading refreshes that space's timestamp.

### Request

The gateway sends the valid readings from its four configured spaces to
`POST <IOT_API_BASE_URL>/devices/reports`. For a base URL ending in `/api/v1`,
the resulting path is `/api/v1/devices/reports`.

Request headers:

```http
Content-Type: application/json
Accept: application/json
X-Device-Key: <provisioned device key>
```

The gateway authenticates with `X-Device-Key`. Keep the key out of the JSON
body. For example, when A-03 has a confirmed fault, the gateway sends the
other three readings together.

```json
{
  "device_id": "GW-01",
  "readings": [
    { "space_id": "A-01", "state": "occupied" },
    { "space_id": "A-02", "state": "vacant" },
    { "space_id": "A-04", "state": "vacant" }
  ]
}
```

| Field | JSON type | Source and meaning |
| --- | --- | --- |
| `device_id` | string | Registered gateway ID from `IOT_DEVICE_ID` |
| `readings` | array of objects | One to four confirmed occupancy readings |
| `readings[].space_id` | string | Assigned space ID from `IOT_SPACE_1` through `IOT_SPACE_4` |
| `readings[].state` | string | `"occupied"` or `"vacant"` |

All fields shown are required. The firmware uses distance locally and sends
only the classification. API IDs such as `GW-01` and `A-01` are separate
from physical labels such as `PROTO-GW-01` and `PROTO-SM-001`.

JSON is constructed in [IoTReporter::post()](src/IoTReporter.cpp) using cJSON,
serialized with `cJSON_PrintUnformatted()`, and passed to `HTTPClient::POST()`.
It exists temporarily in memory and is not saved as a JSON file.

### Reporting schedule

In normal operation, a confirmed change triggers a report. With no changes,
the gateway sends a report every four seconds, measured from the start of
the last successful request. This leaves one second of margin against the
five-second interval in FR-41.

Wi-Fi and HTTP run on a separate FreeRTOS task while sensor scanning and
OLED updates continue. A one-entry queue keeps the latest snapshot during
network delays. If a spot changes during a request, the acknowledgment
applies only to the snapshot sent. The newer snapshot remains pending.

### Backend acknowledgment

For the three readings above, the backend returns HTTP `200` with a body
like this one.

```json
{
  "accepted": true,
  "received_at": "2026-12-15T18:30:00Z",
  "readings_applied": 3
}
```

The firmware records success only for HTTP `200` with boolean `accepted`
set to `true`, a numeric `readings_applied` equal to the number sent, and
a nonempty `received_at` string. It does not validate the timestamp format.
The backend accepts or rejects the submitted readings together. Failed
requests leave the firmware's last successful report time unchanged.

### HTTP retry timing

The gateway uses the following local retry policy for failed occupancy reports.
The API contract specifies the normal reporting cadence and leaves retry delays
to the firmware.

| Failure | Delay before retry |
| --- | --- |
| HTTP 404 | 4 seconds |
| Other HTTP 4xx, including 400, 401 and 422 | 30 seconds |
| Transport errors, HTTP 5xx, invalid acknowledgments and other failures | Start at 1 second with no prior delay. Double the previous delay up to 5 seconds. |

[`ReportingSchedule`](include/ReportingSchedule.h) starts the delay when
the failed request finishes. Even confirmed changes wait for the retry.
The worker then sends the latest eligible readings. A valid acknowledgment
clears the delay.

The gateway enables automatic Wi-Fi reconnection and also calls
`WiFi.reconnect()` at ten-second intervals while disconnected. When the
worker detects reconnection, it clears any retry delay and checks the latest
snapshot immediately.

## SECRETS.H CONFIGURATION

The filename is **`secrets.h`**, plural. Its project-relative location is
`firmware/esp32-prototype/include/secrets.h` in the repository, or
`include/secrets.h` when working inside the firmware project.

Create it from [include/secrets.example.h](include/secrets.example.h).
From the firmware project directory, run this once if `secrets.h` does not
already exist:

```powershell
Copy-Item include\secrets.example.h include\secrets.h
```

The file is excluded from Git. Keep real credentials out of committed files
and Serial logs. The following example contains placeholders, not usable
credentials; replace them with the actual configuration:

```cpp
#pragma once

// Wi-Fi access point used by the ESP32.
#define IOT_WIFI_SSID "YOUR_WIFI_NAME"
#define IOT_WIFI_PASSWORD "YOUR_WIFI_PASSWORD"

// Reachable backend address, including /api/v1; not the complete report URL.
#define IOT_API_BASE_URL "http://192.168.1.50:8000/api/v1"

// Registered backend gateway identity and its issued device key.
#define IOT_DEVICE_ID "GW-01"
#define IOT_DEVICE_KEY "YOUR_PROVISIONED_DEVICE_KEY"

// Backend space assigned to each firmware spot, in spot order 1 through 4.
#define IOT_SPACE_1 "A-01"
#define IOT_SPACE_2 "A-02"
#define IOT_SPACE_3 "A-03"
#define IOT_SPACE_4 "A-04"

// HTTP development setup; HTTPS requires a trusted PEM CA certificate string.
#define IOT_ROOT_CA nullptr
```

| Macro | Configuration requirement |
| --- | --- |
| `IOT_WIFI_SSID` | Nonempty Wi-Fi network name |
| `IOT_WIFI_PASSWORD` | Wi-Fi password; an empty string is supported for an open network |
| `IOT_API_BASE_URL` | Reachable `http://` or `https://` backend base URL, including `/api/v1`; the reporter appends `/devices/reports` |
| `IOT_DEVICE_ID` | Registered gateway API ID, such as `GW-01`, rather than physical name `PROTO-GW-01` |
| `IOT_DEVICE_KEY` | Nonempty backend-issued key for that gateway, transmitted as `X-Device-Key` |
| `IOT_SPACE_1`–`IOT_SPACE_4` | Four nonempty, distinct registered space IDs assigned to the gateway; map to firmware spots 1–4 respectively |
| `IOT_ROOT_CA` | `nullptr` for HTTP; trusted PEM CA certificate string for HTTPS |

For the prototype, follow the [backend setup instructions](../../backend/README.md).
On a fresh database, [`python -m app.seed`](../../backend/app/seed.py) creates
`GW-01` with spaces `A-01` through `A-04`. It prints the device key once
when it creates the gateway. Put that key in `IOT_DEVICE_KEY`. Running the
seed again keeps the existing key.

Use the HTTP example only on a trusted test network. For the LAN test, run
`uvicorn app.main:app --host 0.0.0.0` from the configured `backend` directory.
Set `IOT_API_BASE_URL` to the backend computer's LAN address with port 8000
and the `/api/v1` prefix. On the ESP32, `localhost` refers to the board itself.

`main.cpp` includes `secrets.h` when present and otherwise uses the example
template. The template's empty SSID/key disable reporting while local sensing
continues. Missing required values, duplicate space IDs, an unsupported URL
scheme, or HTTPS without a CA cause reporter initialization to fail. These
local checks do not prove that credentials or backend assignments are valid.

For HTTPS, supply the CA as a C++ string containing the PEM certificate and
provision a correct device clock for certificate validation. Automatic clock
synchronization is not implemented by the reporter, and certificate checking
is not bypassed.

## BUILD AND VERIFICATION

Run these commands in a PlatformIO terminal from `firmware/esp32-prototype`.
The first command builds the firmware. The second uploads it to the
connected board. Rebuild and upload after changing `secrets.h`.

```powershell
pio run -e rymcu-esp32-s3-devkitc-1
pio run -e rymcu-esp32-s3-devkitc-1 -t upload
```

The team confirmed on the prototype that reporting continues when one
sensor has a confirmed fault. To repeat the check, monitor the local
indicators and query `GET /api/v1/spaces` on the backend.

1. Start with all four spaces reporting. Record each space's
   `occupancy.last_valid_report_at`.
2. Simulate two consecutive missed echoes on one sensor. Its LEDs turn off
   and its number blinks on the OLED. The other three spaces continue to
   receive updates. The omitted space keeps its previous timestamp.
3. With the default timeout, check again more than 15 seconds after the
   omitted space's last valid report. Expect `occupancy.outdated` to be
   `true` and `status` to be `"unavailable"` for that space.
4. Restore two matching valid readings. After the backend accepts the next
   report, verify that the timestamp advances and `occupancy.outdated`
   returns to `false`.

## REFERENCES

- Project workbook: IoTSpecifications.xlsx
- [Sensor scanning and display](src/main.cpp)
- [Occupancy reporting](src/IoTReporter.cpp) and [retry schedule](include/ReportingSchedule.h)
- [Backend device reports](../../docs/device-reports.md)
- Local ESP32-S3 Series datasheet v2.2: page 18, note 4 (1.8 V GPIOs)
- Espressif WROOM-2 datasheet: https://documentation.espressif.com/esp32-s3-wroom-2_datasheet_en.pdf
- Espressif DevKitC-1 v1.1 guide: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html
