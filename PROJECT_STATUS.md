# Project status — 2026-12-20

- Baseline: v0.1.0; ten offline protocol unit tests passed on Python 3.12.
- Target: Universal Devices eisy with eisy-ai 2.7.5 Beta (operator confirmed).
- IoX: 6.1.2_18 (operator confirmed).
- PG3x: 3.4.31 (operator confirmed).
- Repository: private, separate from the original PG3 plugin.
- v0.2 development checkpoint: 21 offline tests passed, including two in-process device simulators. The original v1 protocol stays unchanged; the new capability-driven ESP32 v2 protocol is provisional and opt-in per device. See FIRMWARE_PROTOCOL.md.
- Next milestone: implement real MQTT transport including freshness/availability, verify IoX profile and lifecycle APIs, and test with an isolated broker before installation.
- Development approach (operator agreed): implement the complete working plugin and upgraded ESP32 library, using spare ESP32 boards for practical bench debugging. Keep automated tests focused on high-value regressions and failure modes (device isolation, command routing, reconnection and stale state); do not write a unit test for every function. Favor end-to-end smoke tests with debug logging and real hardware. Preserve local operation when eisy or MQTT is unavailable.
- Existing firmware and installed PG3 plugin remain unchanged.
- No hardware access or output commands without explicit operator authorization.
