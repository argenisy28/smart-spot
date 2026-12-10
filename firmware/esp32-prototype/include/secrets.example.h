#pragma once

// Copy to secrets.h (git-ignored). Replace with actual registered values.
// Empty default credentials disable reporting while local sensing still runs.
// Access point credentials; leave SSID empty to run only local sensing.
#define IOT_WIFI_SSID ""
#define IOT_WIFI_PASSWORD ""
// Use the backend computer LAN address, not localhost; include the API path prefix.
#define IOT_API_BASE_URL "http://192.168.1.50:8000/api/v1"
// Registered API ID, which may differ from the physical name PROTO-GW-01.
#define IOT_DEVICE_ID "GW-01"
// Provisioned backend secret; never commit a real value or print it to Serial.
#define IOT_DEVICE_KEY ""
// Ordered mapping from firmware spots 1-4 to spaces assigned to this gateway.
#define IOT_SPACE_1 "A-01"
#define IOT_SPACE_2 "A-02"
#define IOT_SPACE_3 "A-03"
#define IOT_SPACE_4 "A-04"
// HTTPS requires a PEM root CA string and a correct system clock for certificate
// validity. Provision clock synchronization for your deployment before HTTPS.
#define IOT_ROOT_CA nullptr
