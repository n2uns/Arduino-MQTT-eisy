"""MQTT bridge with a serialized state model. No output replay."""
import logging
import ssl
import threading
import time
import uuid
from bridge import Bridge
from protocol import ProtocolError

LOG = logging.getLogger(__name__)


class MqttTransport:
    def __init__(self, settings, observer, logger=LOG):
        import paho.mqtt.client as mqtt
        self.mqtt = mqtt
        self.settings = settings
        self.observer = observer
        self.log = logger
        self.bridge = Bridge(settings.devices)
        self.lock = threading.RLock()
        self.last_seen = {}
        self.last_request = {}
        self.active = False
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id="arduino-eisy-" + uuid.uuid4().hex[:16],
                                  clean_session=True, protocol=mqtt.MQTTv311)
        if settings.username:
            self.client.username_pw_set(settings.username, settings.password)
        if settings.tls:
            self.client.tls_set_context(ssl.create_default_context(
                cafile=settings.ca_file or None))
        self.client.reconnect_delay_set(1, 30)
        self.client.max_queued_messages_set(1)
        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect
        self.client.on_message = self.on_message
        self.client.on_subscribe = self.on_subscribe
        self.pending_sub = None

    def start(self):
        with self.lock:
            self.active = True
            self.client.connect_async(self.settings.host, self.settings.port, 30)
            self.client.loop_start()

    def stop(self):
        with self.lock:
            self.active = False
            self.bridge.disconnect()
            self.last_seen.clear()
            self.observer.broker(False)
        self.client.disconnect()
        self.client.loop_stop()

    def on_connect(self, client, userdata, flags, reason, properties):
        with self.lock:
            if not self.active or reason.is_failure:
                self.log.warning("MQTT connection not established")
                return
            self.bridge.disconnect()
            self.last_seen.clear()
            self.last_request.clear()
            result, mid = client.subscribe([(t,0) for t in self.bridge.subscriptions()])
            self.pending_sub = mid if result == self.mqtt.MQTT_ERR_SUCCESS else None
            if self.pending_sub is None:
                self.log.error("MQTT subscribe failed")

    def on_subscribe(self, client, userdata, mid, reason_codes, properties):
        with self.lock:
            if not self.active or mid != self.pending_sub:
                return
            self.pending_sub = None
            if not reason_codes or any(r.is_failure for r in reason_codes):
                self.log.error("MQTT subscriptions rejected; outputs remain disabled")
                return
            for topic, payload in self.bridge.connect():
                self._publish(topic, payload)
            self.observer.broker(True)
            self.log.info("MQTT connected and subscriptions active")

    def on_disconnect(self, client, userdata, flags, reason, properties):
        with self.lock:
            self.pending_sub = None
            self.bridge.disconnect()
            self.last_seen.clear()
            self.observer.broker(False)
            self.log.info("MQTT disconnected")

    def _publish(self, topic, payload):
        if not self.active or not self.client.is_connected():
            return False
        # QoS 0, non-retained; no application replay or offline queue.
        return self.client.publish(topic,payload,qos=0,retain=False).rc == self.mqtt.MQTT_ERR_SUCCESS

    def request(self, topic):
        with self.lock:
            if not self.bridge.connected:
                return
            cfg = self.bridge.configs.get(topic)
            if cfg is None:
                return
            if time.monotonic() - self.last_request.get(topic, -1e9) < 2:
                return
            self.last_request[topic] = time.monotonic()
            if cfg.protocol == 2:
                self._publish(topic + "/v2/request",
                              '{"version":2,"request":"capabilities_and_snapshot"}')
            else:
                self._publish(topic + "/Discovery","1")

    def discover(self):
        for topic in self.bridge.configs:
            self.request(topic)

    def on_message(self, client, userdata, msg):
        with self.lock:
            if not self.active or not self.bridge.connected:
                return
            try:
                event = self.bridge.receive(msg.topic, msg.payload, msg.retain)
                if event is None:
                    return
                kind, address, body = event
                base = next((t for t,c in self.bridge.configs.items()
                             if self._address(t,c.protocol) == address), None)
                if base is None:
                    return
                if kind in ("status","state"):
                    self.last_seen[base] = time.monotonic()
                if kind in ("capabilities","snapshot_required"):
                    self.last_seen.pop(base,None)
                self.observer.event(base, self.bridge.configs[base].protocol, event)
                if kind == "snapshot_required":
                    self.request(base)
            except ProtocolError as exc:
                self.log.warning("Rejected malformed MQTT message: %s", exc)
            except Exception:
                self.log.error("MQTT event processing failed", exc_info=True)

    def _address(self, topic, protocol):
        dev = self.bridge.modern[topic] if protocol == 2 else self.bridge.legacy.devices[topic]
        return dev.address

    def poll(self):
        with self.lock:
            if not self.bridge.connected:
                return
            for topic in self.bridge.configs:
                age = time.monotonic() - self.last_seen.get(topic,-1e9)
                if age > self.settings.timeout:
                    self.last_seen.pop(topic,None)
                    dev = self.bridge.modern.get(topic)
                    if dev:
                        dev.reset()
                    self.observer.stale(topic)
                    self.request(topic)

    def command(self, topic, channel, value):
        with self.lock:
            if time.monotonic() - self.last_seen.get(topic,-1e9) > self.settings.timeout:
                raise ProtocolError("No recent device state; output blocked")
            dest,payload = self.bridge.command(topic,channel,value)
            if not self._publish(dest,payload):
                raise ProtocolError("Broker not connected; output not sent")
