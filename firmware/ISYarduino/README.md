# ISYarduino v2 — ESP32 bench candidate

Copy the ISYarduino directory into your Arduino libraries directory. Install
ArduinoJson 7 and PubSubClient 2.8 using Arduino Library Manager; select your
ESP32 board and open BenchTest. Copy secrets.example.h to secrets.h and fill in
your own Wi-Fi/broker settings locally. Use distinct device topics for two boards.
Don't upload secrets.h to GitHub. 115200 baud serial.

The sketch drives no GPIO. Inputs and outputs are simulated variables, including
a separate requested value and reported feedback. For your real project, register
pointers to application-owned variables, guard local output logic independently,
and call poll frequently. Networking runs in its own FreeRTOS task to avoid
waiting on a socket in your application loop. The library assumes Wi-Fi is
managed by the application and remains alive for the life of the sketch. Use one
library instance per board. No persistent log files or flash log writes.

The library uses non-retained QoS 0 MQTT messages; initial discovery sends a
full state snapshot, and subsequent full snapshots every 15 seconds provide
freshness. The ESP32 supports up to 32 channels subject to the 8192-byte packet
buffer. Numeric values are limited to +/-1000000 matching the prototype IoX
editor. Binary output requests are 0/100. No auto output reset or automatic
command replay on reconnect. The application's own fail-safe policy is required.

Bench sketch uses plain MQTT on a trusted isolated LAN. Production deployments
should use broker authentication and topic ACLs plus TLS where appropriate;
pass an appropriately configured WiFiClientSecure to the library instead of
WiFiClient. Do not expose a plaintext broker to the internet.

Not yet compiled against an installed ESP32 Arduino toolchain; first bench
verification must include compilation, flash and serial output inspection.
