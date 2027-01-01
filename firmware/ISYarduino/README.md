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

A first ESP32 bench run was reported working by the project owner on
2027-01-01. Complete the remaining multi-board, reconnection and simulated
output checks before deploying to physical equipment. See the repository
[installation guide](../../INSTALL.md) and [bench checklist](../../BENCH_TEST.md).

## Public API reference

The complete parameter descriptions, validation rules, return values and
lifetime requirements are documented in [ISYarduino.h](src/ISYarduino.h).

| Method | Purpose |
| --- | --- |
| `ISYarduino(Client &network)` | Construct one long-lived instance using your WiFiClient (or a configured TLS client). |
| `addDigitalInput(id, label, &feedback)` | Report a boolean input such as a limit switch. |
| `addDigitalOutput(id, label, &requested, &feedback)` | Receive a boolean request and report actual output state separately. |
| `addAnalogInput(id, label, &feedback, unit, low, high)` | Report a numeric reading in engineering units. |
| `addAnalogOutput(id, label, &requested, &feedback, unit, low, high)` | Receive a numeric request and report the actual applied value separately. |
| `begin(host, port, topic, user, password, debug)` | Start the background MQTT task; true means it started, not that the broker is connected. |
| `poll()` | Sample feedback and deliver valid queued requests; call frequently from your application loop. |
| `connected()` | Check whether MQTT is online and a valid full snapshot has been published locally; not a guarantee of eisy receipt or physical safety. |

All four channel registration methods return a boolean. Check for false before
calling begin(). Channel IDs are stable, unique 1–32-character identifiers
starting with an ASCII letter, followed by ASCII letters, digits or underscores.
Units and labels are metadata; analog values are actual engineering values
(without implicit scaling), within inclusive declared limits.
Use a distinct base topic per ESP32 and configure the corresponding eisy
device entry with protocol 2. Keep real credentials in your local secrets.h.

### Example: registering a battery measurement and a simulated relay

These are application-owned variables, not GPIO assignments. Register them once
in setup(), after starting your serial port and Wi-Fi. The network client and
variables must remain alive for the whole sketch.

```cpp
#include <WiFi.h>
#include <ISYarduino.h>

WiFiClient network;
ISYarduino isy(network);
double batteryVoltage = 12.6;
bool relayRequested = false;
bool relayFeedback = false;

// Call in setup(), after Serial.begin(115200) and WiFi.begin(...).
bool registerChannels() {
  bool ok = isy.addAnalogInput("battery_v", "Battery voltage",
                              &batteryVoltage, "V", 0.0, 20.0);
  ok &= isy.addDigitalOutput("relay_1", "Simulated relay",
                            &relayRequested, &relayFeedback);
  return ok && isy.begin("YOUR_BROKER_ADDRESS", 1884, "bench/esp32-a",
                         nullptr, nullptr, ISYarduino::Debug::Verbose);
}

void loop() {
  isy.poll();
  // Simulation only; real applications must validate requests and interlocks,
  // then report actual observed output state.
  relayFeedback = relayRequested;
  delay(10);
}
```

For physical equipment, keep the application's own safe-state and disconnect
policy independent of the library. An MQTT command changes the requested
variable, not a GPIO. The library does not reset requested or feedback values
when MQTT drops. Use the separate feedback variable to report what actually
happened, including when an interlock prevents a request from being applied.

### Debug levels

| Level | Serial output |
| --- | --- |
| `ISYarduino::Debug::Off` | No library messages |
| `ISYarduino::Debug::Normal` | Startup, MQTT reconnects, discovery and errors (default) |
| `ISYarduino::Debug::Verbose` | Normal plus queued commands and changed feedback/state publication |

The caller initializes Serial (115200 baud in BenchTest). Messages can be
skipped when the serial buffer is full; serial diagnostics never write log files
to ESP32 storage.

## Support

For questions or Beta feedback, email [kevin@kevin-graff.com](mailto:kevin@kevin-graff.com).
Please include the plugin/library version and a short description; redact
passwords, PG3INIT, auth tokens and other private information from logs.
