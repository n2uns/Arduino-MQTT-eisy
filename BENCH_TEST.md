# v0.2.0 bench verification — not installed

Target: IoX 6.1.2_18, PG3x 3.4.31, eisy-ai 2.7.5 Beta.
This candidate was assembled using the UDI interface API and the eisy-ai
plugin example. Exact package registration and profile loading on that
eisy still need verification. The .iox_plugin.json descriptor supplies
registration metadata; static profile XML supplies the IoX node definitions.
If the new generator insists on regenerating a profile from its descriptor,
do not overwrite these checked-in profiles; first review the registration
workflow. This is not yet a store package or production release.

## Preparation
1. Leave the original installed plugin and all real devices unchanged.
2. Review the files on the v0.2-development branch. Use a separate plugin
   slot and an isolated MQTT test topic namespace with appropriate broker ACLs.
3. Confirm the actual broker hostname and listener port, and whether TLS
   and authentication are required. The default is 1883, not the legacy
   source's ambiguous 1884. Do not send real credentials in chat or commit.
4. Compile firmware/ISYarduino/examples/BenchTest using Arduino IDE with
   ESP32 Arduino core, ArduinoJson 7 and PubSubClient 2.8. Copy the example
   secrets to secrets.h locally. Use bench/esp32-a and bench/esp32-b on the
   two spare boards. The example drives no physical GPIO.
5. Register/install the plugin in the separate slot only when Kevin approves.
   Configure both topics with protocol 2 and outputs_enabled false.

## Focused smoke checks
- Serial: boot, MQTT connect, capability and full state messages; no log files.
- eisy: two distinct device parents and their named input/output children;
  verify each receives changing simulated input and a negative temperature.
  The ST validity field must read current before using its GV0 value.
  Generic numeric editor (legacy UOM 56) is not an engineering-unit mapping;
  the unit is carried in the node name. Precision is two decimals.
- Disconnect one ESP32: the other continues reporting. Within 45 seconds plus
  the poll interval the stopped device/channel ST should become stale; a
  broker disconnect should invalidate all data. Reconnect and verify fresh
  capability/snapshot messages with no command replay.
- With explicit operator permission, enable outputs only on one bench board.
  Send the other board no command, change the simulated relay and setpoint,
  and verify that observed feedback, not optimistic status, updates.
- Restart plugin and reboot ESP32 separately; no activation should result
  from restart. For a legacy simulator or spare legacy firmware, use protocol
  1 and verify discovery/status first; legacy silence is unknown, not OFF.
- Check serial output and plugin logs for unexpected errors. Save serial logs
  on the computer if needed. Do not write logs on the ESP32.

## Known limits
No real broker, ESP32 compiler or live IoX was available for this development
checkpoint. Python tests and static checks are not hardware or registration
verification. Channel profiles are static generic numeric/binary types with
device parents and dynamically created per-channel children; semantic UOM
mapping is deferred. Numeric display range is +/-1000000 with two decimals.
The plugin never auto-deletes an existing node; removed channels are marked
stale. After an incompatible protocol/channel type change, review and remove
the affected node manually before reusing the address. Legacy hardware does
not have a heartbeat; 45-second inactivity is treated as stale, which blocks
commands until fresh status arrives. If this is inconvenient, upgrade that
device rather than silently disabling the stale-data guard.
Session and sequence checks are not security-grade replay protection. Use
an authenticated isolated broker and ACLs; no physical output testing until
the bench results and local firmware interlocks are reviewed.
