# Installation — eisy and ESP32 bench preview

This guide uses a locally registered development plugin, not a published
Universal Devices store product. Tested on one eisy and one ESP32 in the
author's workshop. Do not overwrite an existing working plugin or firmware.

## 1. Prerequisites

- eisy with eisy-ui and local plugin development access.
- Python 3, pip and an SSH admin login on eisy.
- An existing MQTT broker reachable from eisy and the ESP32.
- Arduino IDE, ESP32 board package, ArduinoJson 7.x, PubSubClient 2.8 or newer.
- A spare ESP32 for bench testing; no attached physical outputs.

The verified host reported IoX 6.1.2 and UDI Python interface 3.4.10,
Python 3.12.14, and Polyglot runtime 3.4.18. The owner had initially reported
IoX 6.1.2_18, PG3x 3.4.31 and eisy-ai 2.7.5 Beta; eisy-ai 2.7.8 was seen
in the live system log. Other versions are not verified.

## 2. Transfer and prepare the plugin

Download the plugin ZIP from the repository README. On Windows PowerShell,
replace YOUR_EISY_IP with your hub IP and adjust the download path as needed:

```powershell
scp "$env:USERPROFILE\Downloads\Arduino-MQTT-eisy-0.2.1-bench.zip" admin@YOUR_EISY_IP:/home/admin/
ssh admin@YOUR_EISY_IP
```

Use your own SSH credentials. Never include passwords or authentication tokens
in chat or shared logs. On eisy, run as admin (not as root):

```sh
cd /home/admin
mkdir Arduino-MQTT-eisy-0.2.1
python3 -m zipfile -e Arduino-MQTT-eisy-0.2.1-bench.zip Arduino-MQTT-eisy-0.2.1
cd Arduino-MQTT-eisy-0.2.1
chmod 755 main.py install.sh
./install.sh
```

Expected result: `Plugin imports OK`. The local development registration in
our bench test did not install Python dependencies automatically. The installer
uses a private `vendor/` directory, not system Python or shared user packages.
Version 0.2.1 adds that directory to the Python module search path before
loading the plugin. A failed import needs to be resolved before installation.

## 3. Register in eisy-ui

From **eisy Plugins → Development → Local Plugins**, click **+**:

| Field | Value |
| --- | --- |
| Name | Arduino-MQTT |
| Description | Multi-device ESP32 MQTT interface |
| Type | Python 3 |
| Path | /home/admin/Arduino-MQTT-eisy-0.2.1 |
| Executable | main.py |
| Run As | admin (the owner of the local source directory) |
| Short Poll | 5 seconds |
| Long Poll | 30 seconds |
| NS Info Poll | 0 |
| Supports Discovery | On |
| OAuth, eisy API Access Required | Off |
| File Support | No files |

Leave unused advanced fields blank. The local UI requires Run As and a name
of at most 15 characters. Save, then select Install and an unused slot.
Do not publish to the Universal Devices store. The static profile included
with this plugin must not be overwritten by a generator.

The plugin should start and show Connected. Inspect the log: the internal
Polyglot MQTT connection and profile installation should succeed. It is
normal to have no devices configured initially.

## 4. Configure the device broker

The internal Polyglot MQTT broker (typically TLS port 8883) is not the
application's device broker. Do not modify it. Check the existing device broker:

```sh
sudo sockstat -46l | grep -E ':(1883|1884|8883)[[:space:]]'
```

In the original installation, a separate Mosquitto listener on port 1884
accepted anonymous connections from localhost. 1883 is the new plugin's
default, so set the actual listener port explicitly. If your broker is local,
a non-publishing subscription check is:

```sh
mosquitto_sub -h 127.0.0.1 -p 1884 -t "bench/connection-check" -W 3 -d
```

CONNACK(0) and SUBACK confirm the local test connection and subscription;
timeout without messages is expected. This does not prove a remote ESP32
can connect. Use an isolated test network; for production use authentication,
per-topic ACLs and TLS as appropriate. Never expose a plaintext anonymous
broker to the Internet.

In the plugin's Configuration tab, set Log Level to Info and save. Add the
following custom parameters (adapt the host, port and TLS to your broker):

| Key | Value |
| --- | --- |
| mqtt_server | 127.0.0.1 |
| mqtt_port | 1884 |
| mqtt_tls | false |
| devices | See JSON below |

```json
[{"topic":"bench/esp32-a","protocol":2,"outputs_enabled":false}]
```

Leave mqtt_user/mqtt_password absent only if your isolated broker permits it.
Otherwise enter them locally, never in GitHub. Save and start/restart only
the new plugin. Look for both the UDI MQTT connection and the device transport
message `MQTT connected and subscriptions active`. The controller reports
broker readiness separately from individual device freshness.

## 5. Install the ESP32 library and sketch

Download the ISYarduino ZIP from the README. In Arduino IDE select
**Sketch → Include Library → Add .ZIP Library**. Do not replace any existing
legacy ISYarduino library without backing it up. Install ArduinoJson 7.x
and PubSubClient via Library Manager. Select your actual ESP32 board and
serial port. Open **File → Examples → ISYarduino → BenchTest**. Save a copy
of the example in your own sketch folder, then copy `secrets.example.h`
to `secrets.h` in that folder. Edit only your local secrets.h:

```cpp
#define WIFI_SSID "YOUR_WIFI_SSID"
#define WIFI_PASSWORD "YOUR_WIFI_PASSWORD"
#define MQTT_HOST "YOUR_EISY_OR_BROKER_IP"
#define MQTT_PORT 1884
#define MQTT_USER ""
#define MQTT_PASSWORD ""
#define DEVICE_TOPIC "bench/esp32-a"
```

From an ESP32 use the broker's LAN address, not 127.0.0.1. Change the port and
credentials to suit your broker. The sketch's topic must match the plugin
device entry exactly. Verify/compile, upload to the spare board, then open
Serial Monitor at 115200 baud.

Expect MQTT connection, published capabilities and full state, simulated
temperature increasing 0.25 degrees every five seconds, and a toggled
simulated input. No physical outputs are driven. For a second board use a
unique topic (e.g. bench/esp32-b) and add a second device object with
outputs_enabled false. Use [BENCH_TEST.md](BENCH_TEST.md) for remaining checks.

## Troubleshooting and rollback

- Stuck Starting, no log: check service status and local imports;
  `sudo service plugin_SLOT onestatus` (replace SLOT with your slot number).
  Do not launch main.py manually to emulate Polyglot; its environment is set
  up by the service.
- Config notice: add the device JSON and confirm it matches firmware topic.
- Connected, but no device: check the broker LAN address/port, serial output,
  ACLs, and protocol/version; internal port 8883 is a separate connection.
- Invalid/stale readings: check the validity driver ST and channel range.
  A displayed numeric value may be old; never treat unknown as OFF.
- Keep DEBUG logs private. PG3INIT is a credential-bearing value even at INFO;
  redact it, auth tokens and personal settings before sharing.
- To roll back, stop or delete only your new development plugin after
  verifying the slot and saving any configuration needed. Leave the original
  plugin, system Python and broker alone.

## Support

For questions or Beta feedback, email [kevin@kevin-graff.com](mailto:kevin@kevin-graff.com).
Please include the plugin/library version and a short description; redact
passwords, PG3INIT, auth tokens and other private information from logs.
