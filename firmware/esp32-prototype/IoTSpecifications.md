# SMART SPOT — IoT PROTOTYPE SPECIFICATIONS
Prepared by: Felix X. Pagan Gonzalez

Hardware validation: Reported working on the physical prototype.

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

## REFERENCES

- Project workbook: IoTSpecifications.xlsx
- Firmware: [src/main.cpp](src/main.cpp) (bc71604)
- Local ESP32-S3 Series datasheet v2.2: page 18, note 4 (1.8 V GPIOs)
- Espressif WROOM-2 datasheet: https://documentation.espressif.com/esp32-s3-wroom-2_datasheet_en.pdf
- Espressif DevKitC-1 v1.1 guide: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html
