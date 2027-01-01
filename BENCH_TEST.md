# v0.2.1 bench verification — first live run complete

The first local eisy installation, broker connection, profile installation
and single ESP32 bench operation were confirmed on 2027-01-01, using 0.2.0
with the manual vendor-path correction. Version 0.2.1 incorporates this fix.
See INSTALL.md and PROJECT_STATUS.md for exact details. This is not a store
package or production release. Do not overwrite the static profile with a
generator. Remaining check items below are not yet confirmed on hardware.

## Preparation
1. Leave the original installed plugin and all real devices unchanged.
2. Review the public preview source. Use a separate plugin
   slot and an isolated MQTT test topic namespace with appropriate broker ACLs.
3. Confirm the actual broker hostname and listener port, and whether TLS
   and authentication are required. The default is 1883, not the legacy
   source's ambiguous 1884. Do not send real credentials in chat or commit.
4. Compile firmware/ISYarduino/examples/BenchTest using Arduino IDE with
   ESP32 Arduino core, ArduinoJson 7 and PubSubClient 2.8. Copy the example
   secrets to secrets.h locally. Use bench/esp32-a and bench/esp32-b on the
   two spare boards. The example drives no physical GPIO.
5. Register/install the plugin in a separate unused slot only with operator approval.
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
The initial live startup and one-board bench run are verified; the repackaged
0.2.1 installation and remaining hardware checks are not yet verified. Channel profiles are static generic numeric/binary types with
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
