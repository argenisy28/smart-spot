# SMART SPOT — IoT PROTOTYPE SPECIFICATIONS - WIP
Prepared by: Felix X. Pagan Gonzalez

Hardware validation: Reported working on the physical prototype.

IMPORTANT: The IoT reporting system shall transmit occupancy reports
to the backend in accordance with the requirements defined in the 
Smart Spot API Contract [API Contract](../../docs/contract/openapi.yaml).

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
Two consecutive matching classifications confirm a status.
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

## OCCUPANCY REPORT JSON - WIP

The gateway sends the valid readings from its four configured spaces to
`POST <IOT_API_BASE_URL>/devices/reports`. For a base URL ending in `/api/v1`,
the resulting path is `/api/v1/devices/reports`.

Request headers:

```http
Content-Type: application/json
Accept: application/json
X-Device-Key: <provisioned device key>
```

The device key is supplied through the header, not the JSON body. This
endpoint uses device authentication rather than a user JWT.

Example request body when the sensor for A-03 has a confirmed fault:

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
| `device_id` | string | `IOT_DEVICE_ID`; registered backend gateway ID |
| `readings` | array of objects | One entry for each configured spot with a valid reading |
| `readings[].space_id` | string | Corresponding `IOT_SPACE_1` through `IOT_SPACE_4`; registered space assigned to this gateway |
| `readings[].state` | string | Confirmed occupancy classification, mapped as shown below |

All fields shown are required. If all four sensors have confirmed faults, the
gateway skips the request until a valid reading is available. The existing API
registration rules use gateway IDs such as `GW-01` and space IDs such as `A-01`. Physical names such as
`PROTO-GW-01` and `PROTO-SM-001` are separate from these API identifiers.
Example IDs do not create or register backend records automatically.

| Firmware condition | JSON `state` | Reporting behavior |
| --- | --- | --- |
| Confirmed `FREE` | `"vacant"` | Space has no detected vehicle |
| Confirmed `OCCUPIED` | `"occupied"` | Vehicle detected |
| Confirmed `ERROR` | Omitted | The space keeps its last valid backend state and timestamp |
| Uninitialized / CHECKING | No value sent | Wait until all four spots have a confirmed classification |

JSON is constructed in [IoTReporter::post()](src/IoTReporter.cpp) using cJSON,
serialized with `cJSON_PrintUnformatted()`, and passed to `HTTPClient::POST()`.
It exists temporarily in memory and is not saved as a JSON file.

Confirmed changes trigger reports; unchanged occupancy is reported every
four seconds in normal operation, leaving margin below the API's five-second
interval. Wi-Fi and HTTP run on a separate FreeRTOS worker, while sensor
scanning and OLED updates continue. During network delays, pending snapshots
are replaced by the newest state rather than retained as an event history.

### Backend acknowledgment - WIP

The expected response is HTTP `200` with:

```json
{
  "accepted": true,
  "received_at": "2026-12-10T10:00:00-04:00",
  "readings_applied": 3
}
```

The backend supplies `received_at`. The firmware checks boolean `accepted`
is true, `readings_applied` matches the number sent, and `received_at` is a nonempty string;
it does not fully validate timestamp syntax. The whole report is accepted or
rejected. Rejected or failed requests do not advance the last-success time.

### HTTP retry timing

The gateway uses the following local retry policy for failed occupancy reports.
The API contract specifies the normal reporting cadence and leaves retry delays
to the firmware.

| HTTP response | Retry delay | Reason |
| --- | --- | --- |
| 404 Not Found | 4 seconds | The reporting route may become available during deployment. Retrying after four seconds lets the gateway resume promptly once the route is available. |
| 401 Unauthorized | 30 seconds | The device key or registration may need correction. Frequent retries with the same credentials add unnecessary traffic. |
| 422 Unprocessable Entity | 30 seconds | A space assignment or mapping may need correction. The longer delay limits repeated submissions while the mismatch persists. |
| Other 4xx responses | 30 seconds | Keep the default delay for other client errors that may require a configuration or payload change. |

The delay starts when the failed request finishes. Network time can therefore
make the interval between request starts longer than the listed delay.
During the wait, the gateway keeps sensing and retries with the latest complete
snapshot. A Wi-Fi reconnection bypasses the wait. After a valid acknowledgment,
the gateway resumes reporting on confirmed changes and every four seconds
measured from the start of the last successful request.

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

Use the backend computer's reachable LAN IP or hostname. `localhost` on the
ESP32 refers to the ESP32 itself. The example IP address is not a prescribed
project address. The backend must listen on a reachable interface and port.

An administrator registers the gateway and its assigned spaces, then supplies
the device key returned by the backend. Key rotation invalidates the old key;
update this configuration and rebuild/upload the firmware after rotation.
Configuration is compiled into firmware, so other changes to `secrets.h`
also require rebuilding and uploading.

`main.cpp` includes `secrets.h` when present and otherwise uses the example
template. The template's empty SSID/key disable reporting while local sensing
continues. Missing required values, duplicate space IDs, an unsupported URL
scheme, or HTTPS without a CA cause reporter initialization to fail. These
local checks do not prove that credentials or backend assignments are valid.

For HTTPS, supply the CA as a C++ string containing the PEM certificate and
provision a correct device clock for certificate validation. Automatic clock
synchronization is not implemented by the reporter, and certificate checking
is not bypassed.


## REFERENCES

- Project workbook: IoTSpecifications.xlsx
- Firmware: [src/main.cpp](src/main.cpp) (bc71604)
- Local ESP32-S3 Series datasheet v2.2: page 18, note 4 (1.8 V GPIOs)
- Espressif WROOM-2 datasheet: https://documentation.espressif.com/esp32-s3-wroom-2_datasheet_en.pdf
- Espressif DevKitC-1 v1.1 guide: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html
