/*
 * ============================================================
 * Smart Spot - Parking Spot Detection System [PROTOTYPE]
 * ============================================================
 *
 * Controller:
 *   ESP32-S3 DevKitC-1
 *
 * Parking Spot Hardware:
 *   - HC-SR04 Ultrasonic Sensor
 *   - Green LED
 *   - Red LED
 *
 * Display:
 *   - 0.96-inch I2C OLED
 *   - SSD1306
 *   - 128 x 64 pixels
 *
 * Parking Space Available:
 *   Green LED = ON
 *   Red LED   = OFF
 *
 * Parking Space Occupied:
 *   Green LED = OFF
 *   Red LED   = ON
 *
 * Features:
 *   - Sequential ultrasonic measurements
 *   - Reduced ultrasonic sensor interference
 *   - Two consecutive matching readings confirm FREE, OCCUPIED, or ERROR
 *   - ERROR turns both LEDs off when echoes are repeatedly missed
 *   - State-change-only Serial output
 *   - OLED parking availability display
 *
 * ============================================================
 */

// ============================================================
// Library Includes
// ============================================================

#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
// Optional private configuration: the checked-in template keeps reporting disabled by default.
#include "IoTReporter.h"
#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "secrets.example.h"
#endif

// Global lifetime keeps the reporter alive for the FreeRTOS worker that references it.
IoTReporter reporter;

// ============================================================
// Parking Spot Structure
// ============================================================

enum class ParkingState : uint8_t
{
    FREE,
    OCCUPIED,
    ERROR
};

struct ParkingSpot
{
    int id;

    int trigPin;
    int echoPin;

    int greenLedPin;
    int redLedPin;

    // Previous classified reading, including a missed echo (ERROR).
    ParkingState previousState;

    // Confirmed state used by the LEDs, Serial output, and OLED.
    ParkingState spotStatus;

    // True only after two consecutive classified readings agree.
    bool initialized;

    // False at startup; the first reading
    // establishes previousState without confirming a status.
    bool hasPreviousState;
};

// ============================================================
// Parking Spot Definitions
// ============================================================

ParkingSpot parkingSpots[] =
{
    /*
     * Parking Spot 1
     *
     * TRIG  -> GPIO 5
     * ECHO  -> GPIO 6
     * GREEN -> GPIO 7
     * RED   -> GPIO 15
     */
    {1, 5, 6, 7, 15, ParkingState::FREE, ParkingState::FREE, false, false},

    /*
     * Parking Spot 2
     *
     * TRIG  -> GPIO 16
     * ECHO  -> GPIO 17
     * GREEN -> GPIO 18
     * RED   -> GPIO 8
     */
    {2, 16, 17, 18, 8, ParkingState::FREE, ParkingState::FREE, false, false},

     /*
     * Parking Spot 3
     *
     * TRIG  -> GPIO 40
     * ECHO  -> GPIO 39
     * GREEN -> GPIO 21
     * RED   -> GPIO 20
     */
    {3, 40, 39, 21, 20, ParkingState::FREE, ParkingState::FREE, false, false},

     /*
     * Parking Spot 4
     *
     * TRIG  -> GPIO 1
     * ECHO  -> GPIO 2
     * GREEN -> GPIO 42
     * RED   -> GPIO 41
     */
    {4, 1, 2, 42, 41, ParkingState::FREE, ParkingState::FREE, false, false}
};

// Automatically calculate the number of parking spots.
const int NUMBER_OF_SPOTS =
    sizeof(parkingSpots) / sizeof(parkingSpots[0]);

// ============================================================
// Detection Configuration
// ============================================================

// Toy-car prototype threshold used internally to detect occupancy.
// Distance is not stored or reported; outputs show parking status only.
const float DETECTION_DISTANCE_CM = 10.0;

// Maximum amount of time to wait for an ultrasonic echo.
const unsigned long ECHO_TIMEOUT_US = 30000;

// Delay between different HC-SR04 sensors.
const unsigned long SENSOR_SEQUENCE_DELAY_MS = 60;

// ============================================================
// OLED Display Configuration
// ============================================================

// I2C GPIO pins.
const int OLED_SDA_PIN = 12;
const int OLED_SCL_PIN = 13;

// OLED resolution.
const int SCREEN_WIDTH = 128;
const int SCREEN_HEIGHT = 64;

// Common SSD1306 I2C address.
const int OLED_ADDRESS = 0x3C;

// Blink error numbers without adding delays to sensor scanning.
const unsigned long ERROR_BLINK_INTERVAL_MS = 500;
bool errorNumbersVisible = true;
unsigned long lastErrorBlinkMs = 0;

// Display failure must not prevent sensor or LED operation.
// Set true only after the OLED responds and its buffer initializes.
bool oledReady = false;

// Create the OLED display object.
// -1 indicates that no separate reset GPIO is required.
Adafruit_SSD1306 display(
    SCREEN_WIDTH,
    SCREEN_HEIGHT,
    &Wire,
    -1
);

// ============================================================
// Function Prototypes
// ============================================================

float measureDistance(ParkingSpot &spot);
void processParkingSpot(ParkingSpot &spot);
void updateSpotStatus(ParkingSpot &spot, ParkingState currentState);
void updateLEDs(ParkingSpot &spot);
void updateDisplay();

// ============================================================
// System Initialization
// ============================================================

void setup()
{
    // Start serial communication.
    Serial.begin(115200);


    // --------------------------------------------------------
    // Initialize I2C and OLED Display
    // --------------------------------------------------------

    if (Wire.begin(OLED_SDA_PIN, OLED_SCL_PIN))
    {
        // Probe the address: display.begin() alone does not reliably
        // detect an absent OLED. An acknowledgement is not a full
        // display health test, but detects a disconnected device.
        Wire.beginTransmission(OLED_ADDRESS);
        if (Wire.endTransmission() == 0)
        {
            // I2C already uses our custom pins; do not begin it again.
            oledReady = display.begin(
                SSD1306_SWITCHCAPVCC, OLED_ADDRESS, true, false
            );
        }
    }

    if (!oledReady)
    {
        // Log once and continue to initialize the parking hardware.
        Serial.println(
            "ERROR: OLED unavailable. Continuing without display."
        );
    }
    else
    {
        // Only access the display buffer after successful initialization.
        display.clearDisplay();

        display.setTextColor(SSD1306_WHITE);
        display.setTextSize(1);

        display.setCursor(25, 25);
        display.println("Initializing...");

        display.display();
    }

    // --------------------------------------------------------
    // Initialize Parking Spot Hardware
    // --------------------------------------------------------

    for (int i = 0; i < NUMBER_OF_SPOTS; i++)
    {
        // Configure HC-SR04 GPIOs.
        pinMode(parkingSpots[i].trigPin, OUTPUT);
        pinMode(parkingSpots[i].echoPin, INPUT);

        // Configure LED GPIOs.
        pinMode(parkingSpots[i].greenLedPin, OUTPUT);
        pinMode(parkingSpots[i].redLedPin, OUTPUT);

        // Ensure TRIG begins LOW.
        digitalWrite(parkingSpots[i].trigPin, LOW);

        // No state is confirmed at startup. Keep both LEDs off
        // until two consecutive classified readings agree.
        digitalWrite(parkingSpots[i].greenLedPin, LOW);
        digitalWrite(parkingSpots[i].redLedPin, LOW);
    }


    // --------------------------------------------------------
    // Serial Startup Information
    // --------------------------------------------------------

    Serial.println();
    Serial.println("====================================");
    Serial.println("Smart Parking Detection System");
    Serial.println("System Started");

    // Show CHECKING until each spot has a confirmed status.
    updateDisplay();
    lastErrorBlinkMs = millis();
    Serial.println("====================================");

    // Start reporting only after local hardware initialization. Configuration macros expand
    // to string literals, so their storage remains valid after setup() returns.
    const IoTReporter::Config reportingConfig = {
        IOT_WIFI_SSID, IOT_WIFI_PASSWORD, IOT_API_BASE_URL,
        IOT_DEVICE_ID, IOT_DEVICE_KEY,
        {IOT_SPACE_1, IOT_SPACE_2, IOT_SPACE_3, IOT_SPACE_4}, IOT_ROOT_CA
    };
    // Network connection happens inside the worker; begin() does not wait for Wi-Fi or HTTP.
    if (!reporter.begin(reportingConfig)) {
        Serial.println("IoT reporting disabled: check configuration/task allocation.");
    }
}


// ============================================================
// Main Program Loop
// ============================================================

void loop()
{
    /*
     * Process each parking spot sequentially.
     *
     * Only one HC-SR04 is triggered at a time to reduce
     * ultrasonic interference between nearby sensors.
     */
    for (int i = 0; i < NUMBER_OF_SPOTS; i++)
    {
        processParkingSpot(parkingSpots[i]);

        // Allow ultrasonic signals from the previous
        // measurement to dissipate.
        delay(SENSOR_SEQUENCE_DELAY_MS);

        // Refresh blinking errors even when the confirmed status is unchanged.
        const unsigned long now = millis();
        if (oledReady && now - lastErrorBlinkMs >= ERROR_BLINK_INTERVAL_MS)
        {
            lastErrorBlinkMs = now;
            errorNumbersVisible = !errorNumbersVisible;
            for (int j = 0; j < NUMBER_OF_SPOTS; j++)
            {
                if (parkingSpots[j].initialized &&
                    parkingSpots[j].spotStatus == ParkingState::ERROR)
                {
                    updateDisplay();
                    break;
                }
            }
        }
    }
}


// ============================================================
// Parking Spot Processing
// ============================================================

void processParkingSpot(ParkingSpot &spot)
{
    float distance = measureDistance(spot);

    // Classify this measurement without changing the confirmed status.
    // currentState is temporary; previousState and spotStatus persist
    // in each spot's structure between normal passes through loop().
    // A missed echo participates in the same two-reading confirmation.
    const ParkingState currentState = (distance < 0)
        ? ParkingState::ERROR
        : ((distance <= DETECTION_DISTANCE_CM)
            ? ParkingState::OCCUPIED : ParkingState::FREE);

    if (!spot.hasPreviousState)
    {
        // First reading at startup:
        // establish a baseline and wait for the next normal scan.
        spot.previousState = currentState;
        spot.hasPreviousState = true;
        return;
    }

    if (spot.previousState != currentState)
    {
        // Readings disagree: remember the new reading, but keep the
        // confirmed spotStatus and its outputs unchanged.
        spot.previousState = currentState;
    }
    else if (!spot.initialized || spot.spotStatus != currentState)
    {
        // Readings agree: publish the first confirmed status or a change.
        // No update is needed when the confirmed status already matches.
        updateSpotStatus(spot, currentState);
    }
}


// ============================================================
// Confirmed Parking Spot Status Update
// ============================================================

void updateSpotStatus(ParkingSpot &spot, ParkingState currentState)
{
    // Called only after two consecutive classified readings agree.
    spot.spotStatus = currentState;
    spot.initialized = true;

    // Only copies confirmed state to a fixed-size queue. HTTP never runs here.
    // Convert the sensor enum to wire-facing states without changing detection or outputs.
    reporter.setSpotState(spot.id,
        currentState == ParkingState::ERROR ? IoTReporter::State::Error :
        (currentState == ParkingState::OCCUPIED ? IoTReporter::State::Occupied :
                                               IoTReporter::State::Vacant));

    updateLEDs(spot);

    Serial.print("Parking Spot ");
    Serial.print(spot.id);
    Serial.print(": ");

    if (spot.spotStatus == ParkingState::ERROR)
    {
        Serial.println("ERROR");
    }
    else if (spot.spotStatus == ParkingState::OCCUPIED)
    {
        Serial.println("OCCUPIED");
    }
    else
    {
        Serial.println("FREE");
    }

    // Refresh only for initial confirmation or a confirmed status change.
    updateDisplay();
}

// ============================================================
// Ultrasonic Distance Measurement
// ============================================================

float measureDistance(ParkingSpot &spot)
{
    // Ensure TRIG begins LOW.
    digitalWrite(spot.trigPin, LOW);
    delayMicroseconds(2);


    // --------------------------------------------------------
    // Generate HC-SR04 Trigger Pulse
    // --------------------------------------------------------

    digitalWrite(spot.trigPin, HIGH);
    delayMicroseconds(10);
    digitalWrite(spot.trigPin, LOW);


    // --------------------------------------------------------
    // Measure ECHO Pulse
    // --------------------------------------------------------

    unsigned long echoDuration = pulseIn(
        spot.echoPin,
        HIGH,
        ECHO_TIMEOUT_US
    );


    // --------------------------------------------------------
    // Validate ECHO
    // --------------------------------------------------------

    if (echoDuration == 0)
    {
        return -1.0;
    }


    // --------------------------------------------------------
    // Calculate Distance
    // --------------------------------------------------------

    /*
     * Speed of sound:
     * approximately 0.0343 cm/us
     *
     * The ultrasonic signal travels:
     *
     * Sensor -> Object -> Sensor
     *
     * Therefore, the total distance is divided by two.
     */
    float distance =
        (echoDuration * 0.0343) / 2.0;

    return distance;
}


// ============================================================
// Parking Spot LED Control
// ============================================================

void updateLEDs(ParkingSpot &spot)
{
    if (spot.spotStatus == ParkingState::ERROR)
    {
        // Occupancy is unavailable while echoes are missing.
        digitalWrite(spot.greenLedPin, LOW);
        digitalWrite(spot.redLedPin, LOW);
    }
    else if (spot.spotStatus == ParkingState::OCCUPIED)
    {
        // Parking space occupied.
        digitalWrite(spot.greenLedPin, LOW);
        digitalWrite(spot.redLedPin, HIGH);
    }
    else
    {
        // Parking space available.
        digitalWrite(spot.greenLedPin, HIGH);
        digitalWrite(spot.redLedPin, LOW);
    }
}


// ============================================================
// OLED Parking Availability Display
// ============================================================

void updateDisplay()
{
    if (!oledReady)
    {
        return;
    }

    display.clearDisplay();
    display.setTextWrap(false);
    display.setTextColor(SSD1306_WHITE);
    display.setTextSize(1);
    // Default font: 11 characters at 6 pixels each.
    display.setCursor((SCREEN_WIDTH - 11 * 6) / 2, 4);
    display.print("Spot Status");
    display.drawLine(0, 17, SCREEN_WIDTH - 1, 17, SSD1306_WHITE);

    // Four fixed columns keep every prototype spot visible at once.
    static_assert(NUMBER_OF_SPOTS == 4, "OLED layout requires four spots");
    const int cellWidth = SCREEN_WIDTH / NUMBER_OF_SPOTS;
    display.setTextSize(3);

    for (int i = 0; i < NUMBER_OF_SPOTS; i++)
    {
        const ParkingSpot &spot = parkingSpots[i];
        const int left = i * cellWidth;
        const bool occupied = spot.initialized &&
            spot.spotStatus == ParkingState::OCCUPIED;

        if (occupied)
        {
            display.fillRect(left + 2, 26, cellWidth - 4, 32, SSD1306_WHITE);
        }
        display.setTextColor(occupied ? SSD1306_BLACK : SSD1306_WHITE);
        display.setCursor(left + (cellWidth - 18) / 2, 30);

        if (!spot.initialized)
        {
            display.print("-");
        }
        else if (spot.spotStatus != ParkingState::ERROR || errorNumbersVisible)
        {
            display.print(spot.id);
        }
    }

    display.display();
}
