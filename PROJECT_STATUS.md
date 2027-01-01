# Project status — 2027-01-01

## Verified in the owner's workshop

- A local plugin registration succeeded after shortening its name to
  Arduino-MQTT (15-character limit) and setting Run As to admin.
- The development-mode installation did not install udi_interface; the service
  explicitly launches system Python. Installing requirements into a private
  vendor directory and adding that path to main.py fixed startup.
- Python 3.12.14, udi_interface 3.4.10 and paho-mqtt 2.2.0 were used.
- The local plugin connected to Polyglot's TLS MQTT broker, created its
  controller node, installed static profiles, and received short/long polls.
- The separate existing device broker listened on port 1884; local anonymous
  connection and subscription succeeded. Both MQTT connections worked with
  the configured test device; the controller reported broker readiness.
- Owner reported the first ESP32 test worked and observed simulated
  temperature feedback and the device display name.
- The public API header and programming guide now document all methods,
  parameters, lifetimes, request versus feedback, and serial diagnostics.

## Public preview checkpoint

- Plugin 0.2.1 folds the manual dependency-path correction into source and
  provides a private-dependency installer; no protocol/profile behavior
  changes from 0.2.0. Firmware remains 2.0.0.
- Installation guide and complete reusable Arduino library + example are
  included, with allowlisted downloadable packages. MIT license approved.
- Offline tests: 22 passed against this candidate; Python syntax and both
  ZIP archives verified. The updated
  installation package still needs a complete repeat on an actual eisy.

## Remaining hardware verification

Multi-device isolation on two real ESP32s, broker/device disconnection and
recovery, command delivery/actual feedback with simulated outputs, restart
behavior, mixed legacy/v2 operation, and any physical output validation.
No production release or store publication claimed. Preserve independent
local application operation and do not operate physical outputs without
explicit operator authorization. No flash logging on ESP32.
