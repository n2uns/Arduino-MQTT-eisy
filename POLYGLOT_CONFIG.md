# Arduino MQTT configuration

Start in a separate plugin slot. No devices are configured by default.
Set custom parameters:

- mqtt_server: broker hostname (default localhost)
- mqtt_port: actual listener port (default 1883; legacy installations may use 1884)
- mqtt_user, mqtt_password: broker credentials if required. Never commit these.
- mqtt_tls: true/false (default false; enable for non-isolated networks)
- mqtt_ca_file: optional CA file path for TLS verification
- state_timeout: seconds without fresh device state; default 45
- devices: JSON array, for example:
  [{"topic":"bench/legacy","protocol":1,"outputs_enabled":false},{"topic":"bench/esp32","protocol":2,"outputs_enabled":false}]

Use unique topics for bench devices. Enable outputs only after validating the
isolated bench equipment. Legacy mqtt_topic is accepted when devices is absent.
A stale or unreported value may remain visible in IoX; the channel ST validity
indicator must be current before use in automation. Broker connected does not
mean individual devices are connected.
