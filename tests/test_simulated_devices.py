"""In-process simulated publishers; no real MQTT broker or equipment."""
import json
import unittest
from bridge import Bridge, DeviceConfig


class LegacySimulator:
    def __init__(self, topic):
        self.topic = topic
        self.relay = 0

    def receive(self, topic, payload):
        if topic == self.topic + "/Discovery" and payload == "1":
            return [(self.topic + "/Discovery", '{"DO1":"Legacy relay"}'),
                    (self.topic + "/status", json.dumps({"DO1":self.relay}))]
        if topic == self.topic + "/cmd":
            self.relay = json.loads(payload)["DO1"]
            return [(self.topic + "/status",json.dumps({"DO1":self.relay}))]
        return []


class ESP32Simulator:
    def __init__(self, topic):
        self.topic = topic
        self.relay = 0
        self.seq = 0
        self.session = "simulated_boot"

    def state(self):
        self.seq += 1
        return (self.topic + "/v2/state",json.dumps({
            "version":2,"session":self.session,"seq":self.seq,"full":True,
            "values":{"aux":self.relay,"temperature":-2.5}}))

    def receive(self, topic, payload):
        msg = json.loads(payload)
        if topic == self.topic + "/v2/request" and msg.get("request") == "capabilities_and_snapshot":
            return [(self.topic + "/v2/capabilities",json.dumps({
                "version":2,"session":self.session,"channels":{
                    "aux":{"kind":"binary","direction":"output","label":"Aux relay"},
                    "temperature":{"kind":"number","direction":"input","label":"Temperature",
                                   "unit":"C","min":-40,"max":125}
                }})),self.state()]
        if topic == self.topic + "/v2/command" and msg.get("session") == self.session:
            if msg.get("channel") == "aux" and msg.get("value") in (0,100):
                self.relay = msg["value"]
                return [self.state()]
        return []


class SimulatedDeviceTests(unittest.TestCase):
    def test_two_simulated_devices(self):
        bridge = Bridge([DeviceConfig("old",outputs_enabled=True),
                         DeviceConfig("new",protocol=2,outputs_enabled=True)])
        legacy, modern = LegacySimulator("old"), ESP32Simulator("new")
        def publish(topic,payload):
            for device in (legacy,modern):
                for t,p in device.receive(topic,payload):
                    if t in bridge.subscriptions():
                        bridge.receive(t,p)

        for request in bridge.connect():
            publish(*request)
        self.assertEqual(bridge.legacy.devices["old"].values,{"DO1":0})
        self.assertEqual(bridge.modern["new"].values,{"aux":0,"temperature":-2.5})
        publish(*bridge.command("old","DO1",100))
        self.assertEqual(legacy.relay,100)
        self.assertEqual(modern.relay,0)
        publish(*bridge.command("new","aux",100))
        self.assertEqual(modern.relay,100)
        self.assertEqual(bridge.modern["new"].values["aux"],100)
        bridge.disconnect()
        modern.relay = 0
        for request in bridge.connect():
            publish(*request)
        self.assertEqual(bridge.modern["new"].values["aux"],0)
        self.assertEqual(legacy.relay,100)


if __name__ == "__main__":
    unittest.main()
