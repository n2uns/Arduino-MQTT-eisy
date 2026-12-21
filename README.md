# Arduino-MQTT-eisy — v0.2.0 bench candidate

**Development only.** This branch contains the Python eisy plugin, MQTT transport, legacy and ESP32 v2 protocol handlers, static IoX profiles and a reusable ESP32 Arduino library. It has not been installed on a real eisy or compiled for ESP32 in this environment.

Start with [BENCH_TEST.md](BENCH_TEST.md) and [POLYGLOT_CONFIG.md](POLYGLOT_CONFIG.md). The [firmware library](firmware/ISYarduino/README.md) includes a no-GPIO bench sketch. Build separate, allowlisted packages with `python3 build_packages.py`. Run the focused Python verification with `python3 -m unittest discover -s tests -v`.

One controller manages separate device parents and discovered channel child nodes. Legacy and v2 devices can coexist. Serial-only ESP32 diagnostics, default read-only configuration, feedback-driven output status, and a 15-second full snapshot/45-second stale-state timeout are the initial bench design. The older firmware library remains unchanged; this v2 library is a separate implementation. The new registration descriptor and static profiles require verification on the target PG3x/eisy-ai version before installing.

## Previous v0.1.0 baseline and original design notes

## Objective

Migrate Kevin's original one-device PG3/PG3x Arduino MQTT plugin into a
maintainable multi-device eisy/IoX plugin. Keep the installed legacy plugin
and Arduino firmware untouched until the replacement is independently tested.

This checkpoint is a transport-independent Python protocol core, not an
installable eisy plugin. It does not connect to a broker or drive hardware.

## Source review

- [Legacy plugin](https://github.com/n2uns/Audrino_Mqtt/tree/Audrino_Mqtt):
  main.py, POLYGLOT_CONFIG.md, profile/editor/editors.xml, requirements.txt.
- [Arduino library](https://github.com/n2uns/ISYandrino/tree/main):
  ISYarduino/ISYarduino.h, example, shed, and Sonoff sketches.
- [eisy-ai](https://github.com/UniversalDevicesInc/eisy-ai/tree/main):
  README, generated-style entry point, controller, and IoX plugin descriptor.
  eisy-ai is an AI-assisted plugin authoring and management tool, not itself
  the new runtime for this plugin. Its sample uses udi_interface>=3.4.10.
  Exact generation/installation workflow must be confirmed on Kevin's eisy.

## Verified legacy MQTT contract

For each configured device topic (for illustration, shed):

| Topic | Direction | Payload |
| --- | --- | --- |
| shed/Discovery | Plugin to device | 1 (literal text) |
| shed/Discovery | Device to plugin | JSON object mapping channel keys to display names |
| shed/status | Device to plugin | JSON object mapping channel keys to numeric values |
| shed/cmd | Plugin to device | One JSON output channel and value |

Discovery must preserve the capital D. Do not send output commands to request
status. Digital input/output values are 0 and 100; analog values use the
firmware's scaled representation (integer / 100 on transmit, multiplied by
100 when receiving a command). The legacy editor limits analog values to
0–100000 with 2 decimal places and UOM 56; digital UOM 78 has states 0 and 100.
Do not assume analog values are all percentages or volts.

| Channel | Legacy IOx driver | Direction |
| --- | --- | --- |
| DI1–DI5 | GV0–GV4 | Input |
| DO1–DO5 | GV5–GV9 | Output |
| AI1–AI5 | GV11–GV15 | Input |
| AO1–AO5 | GV16–GV20 | Output |

The original controller's drivers omit GV20 despite handling AO5. The
prototype covers this channel explicitly. The original documentation says
port 1883 but the legacy code defaults to 1884; actual broker settings are
to be confirmed, not guessed.

## Proposed architecture

- One broker connection and controller.
- Explicit repeatable list of device names/topics; no unrestricted wildcard
  discovery. Preserve single-device mqtt_topic migration as an adapter option.
- A separate device node per configured topic, with stable address and
  isolated channel state. Proposed device-specific dynamic profile definitions
  preserve each device's discovered labels; confirm generator/runtime support.
- Keep transport, state model, dynamic profile and IoX integration separate.
- Subscribe only to configured status and Discovery topics; ignore request
  echoes. Do not subscribe to output command topics.
- No retained commands, no command replay on reconnect, no optimistic output
  status. Report broker state separately from device reachability.
- Keep credentials out of code, fixtures and logs; deployment settings are
  provided separately. Confirm broker connectivity/security on the target.

## Important firmware findings

The existing firmware publishes status only following a value change.
Discovery returns names, not values. Unchanged zero-valued channels may never
report at startup. There is no verified periodic heartbeat or last-will
per device, or guaranteed complete status snapshot after reconnect. Therefore
broker connectivity cannot prove individual devices are alive. Unknown state
must remain unknown, not inferred to be OFF. A future firmware revision could
send a complete snapshot on discovery/reconnect and heartbeat/availability
messages, compatible with legacy clients where feasible.

The original C++ arrays for last values have five elements but use indexes
1 through 5: index 5 is out of bounds. Address this separately in a controlled
firmware revision. No firmware changes in this checkpoint.

## Development sequence

1. Source review and isolated protocol model — complete (10 unit tests).
2. Confirm eisy IoX/PG3x and eisy-ai versions; choose generation workflow.
   Verify profile schema, stable addressing, node-status UOM, and registration.
3. Implement broker transport, typed configuration, dynamic profiles,
   persistence, lifecycle, reconnect and logging; offline integration tests
   with a simulated publisher for at least two devices.
4. Install separately from legacy plugin only with operator approval.
   Start with test topics and read-only discovery/status; no physical outputs.
5. Test an isolated non-critical output with operator approval; establish
   reliable state, restart handling and migration/rollback.
6. Review repository destination and publish only after approval.

## Run the tests

From this directory, with Python 3.10+ (tested with Python 3.12):

    python -m unittest discover -s tests -v

No dependency installation or network access is required. The registry
is intentionally single-threaded; the adapter must serialize MQTT callbacks
and command requests. It accepts only known channels, strict legacy digital
values, finite analog values in the prior editor range, and configured
topics. It does not persist discovery/state or report real availability.
The generated node address scheme is provisional until validated in IoX.

## Next information needed

- eisy firmware/IoX and PG3x versions, and whether eisy-ai is installed.
- Whether the new plugin should live in a separate repository or a
  development branch in the current repository.
- Actual MQTT broker port and device topics later; no credentials needed
  during development.
