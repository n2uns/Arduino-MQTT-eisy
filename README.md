# Arduino-MQTT-eisy

A multi-device MQTT plugin for Universal Devices eisy, with a reusable Arduino
library for ESP32 projects. Maintain the application's own control logic on the
ESP32 while eisy receives status and sends optional output requests.

**Public bench preview:** plugin 0.2.1, firmware library 2.0.0. The first live
eisy installation and single-ESP32 simulated-I/O run worked with plugin 0.2.0
plus the local dependency-path fix. Version 0.2.1 incorporates that fix; its
repackaged installation has not yet been repeated on the real hub. Multi-board,
legacy hardware, reconnection, and physical-output testing remain outstanding.

## Start here

- [Installation guide](INSTALL.md): eisy and ESP32, from ZIP to first bench run.
- [Plugin configuration](POLYGLOT_CONFIG.md): broker, devices and permissions.
- [ISYarduino programming guide](firmware/ISYarduino/README.md) and
  [documented public API](firmware/ISYarduino/src/ISYarduino.h).
- [Bench test checklist](BENCH_TEST.md) and [verified status](PROJECT_STATUS.md).
- [MQTT protocol](FIRMWARE_PROTOCOL.md): legacy v1 and extensible v2.

## Download

- [eisy plugin 0.2.1 ZIP](downloads/Arduino-MQTT-eisy-0.2.1-bench.zip)
- [ISYarduino 2.0.0 ZIP for Arduino IDE](downloads/ISYarduino-2.0.0-bench.zip)

Or build the two allowlisted ZIPs from the repository root:
`python3 build_packages.py`. They exclude local credentials, logs, dependency
directories and generated firmware files.

## Design

One plugin controller, separate device parents identified by unique MQTT
topics, and dynamically created channel child nodes. The application declares
read-only digital/analog inputs or requested outputs with separate actual
feedback. No physical GPIO is handled by the library. The IoX device name is
the topic passed through UDI's name validator (for example, `my-yard` is an
easy-to-read topic and node name). A slash is allowed in MQTT topics but may
be removed from the displayed name. Keep topic and channel IDs stable.

- Legacy and protocol-v2 device configurations can coexist; explicitly choose
  the protocol per device.
- Serial-only ESP32 diagnostics; no log files on the device.
- The ESP32 application keeps running independently of eisy.
- Output commands are disabled by default, and never assume a command
  succeeded until actual state is reported.
- Full state every 15 seconds; stale data after 45 seconds by default. Legacy
  devices without a heartbeat may become stale.
- The library supports 32 channels, subject to its 8192-byte MQTT buffer.
  Analog state is displayed with generic numeric units, not automatic IoX
  engineering-unit mapping.

## Verify

Run the focused offline tests with `python3 -m unittest discover -s tests -v`.
The tests exercise protocol parsing, multi-device isolation, transport routing,
freshness and plugin integration using fake dependencies. See the bench
checklist for actual hardware validation. Do not use unverified data to control
real equipment; implement independent application interlocks and fail-safe
behavior.

## Origins and license

This community project is based on the author's earlier
[Arduino MQTT plugin](https://github.com/n2uns/Audrino_Mqtt) and
[Arduino library](https://github.com/n2uns/ISYandrino), with the
[Universal Devices eisy-ai](https://github.com/UniversalDevicesInc/eisy-ai)
development workflow as a reference. It is not an official Universal Devices
plugin or store release. The original MIT notice is retained; the new code
and documentation are also available under [MIT](LICENSE).

## Support

For questions or Beta feedback, email [kevin@kevin-graff.com](mailto:kevin@kevin-graff.com).
Please include the plugin/library version and a short description; redact
passwords, PG3INIT, auth tokens and other private information from logs.
