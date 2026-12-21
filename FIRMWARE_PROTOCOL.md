# ESP32 firmware extension proposal — protocol v2
Status: draft, executable offline reference; not a released firmware contract.

## Compatibility policy

The new plugin must support original ISYarduino firmware and upgraded ESP32
firmware at the same time. Existing firmware remains protocol v1 with the
case-sensitive Discovery, status and cmd topics and unchanged scaling.
Select the protocol explicitly for each configured device; no guessing or
automatic fallback to an older protocol. Keep MQTT transport independent
of both protocol implementations, and keep IoX-specific node mapping outside
the protocol handlers.

For upgraded firmware, the following draft namespaces avoid mixing messages
with legacy devices. Topic <device> is the configured, unique topic prefix.

| Topic | Publisher | Meaning |
| --- | --- | --- |
| <device>/v2/request | Plugin | Request capabilities and a full snapshot |
| <device>/v2/capabilities | ESP32 | Channel definitions and boot session |
| <device>/v2/state | ESP32 | Complete snapshot or incremental state |
| <device>/v2/command | Plugin | Single output request |

Use non-retained messages for this prototype. Output commands must never be
retained, queued for reconnection, or replayed. Outputs disabled by default,
per device; plugin must not modify local output state until actual feedback.

## Discovery and state

Example request:

    {"version":2,"request":"capabilities_and_snapshot"}

Example capabilities:

    {
      "version":2,
      "session":"boot_A",
      "channels":{
        "temperature":{"label":"Temperature","kind":"number","direction":"input","unit":"C","min":-40,"max":125},
        "relay_7":{"label":"Aux relay","kind":"binary","direction":"output"}
      }
    }

Channel IDs are 1–32 ASCII letters/digits/underscores, beginning with a letter.
Choose stable identifiers independent of display names or GPIO assignment.
The prototype supports up to 64 channels per device within the 8192 byte
payload limit, numeric and binary channel kinds, read-only inputs and output
permissions. A device need not use all channels. Numeric ranges must be
finite, ordered, and within the prototype bounds of +/-1e12. Engineering
unit strings are descriptive metadata, not IoX UOM IDs; those require
a validated mapping before creating real IoX nodes. Unknown new kinds or
protocol versions fail closed until supported.

The ESP32 generates a unique boot session ID at each reboot, sends the
capabilities, then publishes a complete snapshot including zero-valued
channels. Every new request/reconnect should produce a fresh snapshot;
increment the sequence for every published state in the same boot session.

    {"version":2,"session":"boot_A","seq":1,"full":true,"values":{"temperature":-5.25,"relay_7":0}}
    {"version":2,"session":"boot_A","seq":2,"full":false,"values":{"temperature":-5.10}}

A full snapshot must contain all declared channel values. Deltas must have
consecutive sequence numbers after a full snapshot. Duplicate and old state
packets are ignored. A gap discards cached state and requires another full
snapshot. Reconnect requires fresh capabilities and state. Session mismatch
state is ignored. Retained messages are not trusted for readiness.

Example output request:

    {"version":2,"session":"boot_A","channel":"relay_7","value":100}

Binary values use 0/100 for continuity; numeric values are engineering values
without implicit x100 scaling. Firmware must independently validate output
requests, session, channel direction, range and local safety interlocks.
The plugin does not guarantee actuation or safety from a published message.
Only real feedback updates state.

## Planned before hardware testing

- Define explicit online/offline and periodic heartbeat/timeout behavior, last
  will, request correlation, stale session/command replay protection and
  acknowledgement semantics. Current session/sequence checks are consistency
  checks, not authentication or a security-grade anti-replay design.
- Add a real MQTT broker adapter with authenticated sessions, TLS where
  appropriate, per-topic ACLs, safe reconnect handling and serial dispatch.
  Request a new snapshot after a sequence gap.
- Validate IoX dynamic profile APIs and supported UOMs. Determine the best
  parent/child node layout when more channels are exposed than one node can
  represent. Versioning should allow future channel types (text, enum,
  counters), richer metadata and additional firmware families without
  altering existing devices' protocol.
- Implement an ESP32 reference firmware library and test on bench hardware;
  no changes to deployed firmware during this offline stage. Confirm contract
  with Kevin before freezing the protocol or reprogramming devices.
- Firmware updates themselves are a separate operation; this protocol does not
  implement OTA. Keep firmware running independently of eisy.

## Prototype verification

Run from repository root: python -m unittest discover -s tests -v

Tests exercise the old protocol unchanged and mixed legacy/new device
message routing, negative sensor values, extended channel IDs, explicit
read-only mode, snapshot readiness, duplicate/gap handling, boot and
reconnection behavior, and invalid protocol/version handling. Tests use
synthetic MQTT messages and do not run a real broker or contact devices.

## ESP32 serial diagnostics (operator-approved)

- Serial-only diagnostics, configurable OFF / NORMAL / DEBUG levels.
- Include millis() timestamps, startup firmware version, Wi-Fi/MQTT lifecycle, discovery, errors and reconnects. DEBUG adds channel changes, command reception and reported feedback.
- No ESP32 log files, flash/EEPROM writes for logs, or large RAM log-history buffers. Capture serial output on the development computer when required.
- Never log credentials or secrets. Avoid repeated unchanged values. Rate-limit diagnostics and avoid blocking the main control loop on serial output.
- eisy plugin logs are separate from device diagnostics. Independent local ESP32 operation must continue if eisy or the broker is unavailable.

## v0.2.0 bench implementation update

The firmware now uses a 15-second periodic full snapshot as heartbeat; the plugin uses a configurable 45-second state timeout by default. A separate FreeRTOS MQTT task keeps socket waits out of the application loop. A bounded queue hands output requests to the application, with boot session checking and short local queue expiry. The prototype implements up to 32 firmware channels (within its 8192-byte buffer), generic numeric/binary IoX channel nodes, and a separate validity driver. Full production replay protection and semantic UOM mapping are not implemented. Static checks and simulated message tests have passed; live transport, registration and ESP32 compilation are still pending.
