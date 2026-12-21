import json
import unittest
from bridge import Bridge, DeviceConfig
from protocol import ProtocolError


def caps(session="boot1", **extra):
    channels = {
        "temperature": {"label": "Temperature", "kind": "number", "direction": "input",
                        "unit": "C", "min": -40, "max": 125},
        "relay_7": {"label": "Relay 7", "kind": "binary", "direction": "output"},
    }
    channels.update(extra)
    return json.dumps({"version": 2, "session": session, "channels": channels})


def state(seq=1, full=True, values=None, session="boot1"):
    return json.dumps({"version": 2, "session": session, "seq": seq, "full": full,
                       "values": values if values is not None else {"temperature": -5.25, "relay_7": 0}})


class MixedFirmwareTests(unittest.TestCase):
    def setUp(self):
        self.b = Bridge([DeviceConfig("shed", outputs_enabled=True),
                         DeviceConfig("esp32", protocol=2, outputs_enabled=True),
                         DeviceConfig("readonly", protocol=2)])
        self.b.connect()

    def report(self, topic="esp32", session="boot1", seq=1):
        self.b.receive(f"{topic}/v2/capabilities", caps(session=session))
        self.b.receive(f"{topic}/v2/state", state(seq=seq, session=session))

    def test_mixed_devices(self):
        self.b.receive("shed/Discovery", '{"DO1":"Power","AI1":"Voltage"}')
        self.b.receive("shed/status", '{"AI1":58.39,"DO1":100}')
        self.report()
        self.assertEqual(self.b.legacy.devices["shed"].values["DO1"], 100)
        self.assertEqual(self.b.modern["esp32"].values["relay_7"], 0)
        self.assertEqual(self.b.modern["esp32"].values["temperature"], -5.25)
        self.assertEqual(self.b.command("shed","DO1",0), ("shed/cmd",'{"DO1":0}'))
        topic, payload = self.b.command("esp32","relay_7",100)
        self.assertEqual(topic, "esp32/v2/command")
        self.assertEqual(json.loads(payload), {"version":2,"session":"boot1","channel":"relay_7","value":100})
        self.assertEqual(self.b.modern["esp32"].values["relay_7"], 0)

    def test_configuration_explicit_and_default_read_only(self):
        self.report("readonly")
        with self.assertRaises(ProtocolError):
            self.b.command("readonly","relay_7",100)
        self.assertIsNone(self.b.receive("esp32/Discovery",'{"DO1":"Relay"}'))
        self.assertIsNone(self.b.receive("unknown/v2/capabilities",caps()))

    def test_snapshot_before_enable(self):
        self.b.receive("esp32/v2/capabilities",caps())
        with self.assertRaises(ProtocolError):
            self.b.command("esp32","relay_7",100)
        with self.assertRaises(ProtocolError):
            self.b.receive("esp32/v2/state",state(values={"relay_7":0}))
        self.assertFalse(self.b.modern["esp32"].ready)
        self.report()

    def test_delta_duplicate_and_gap(self):
        self.report()
        self.b.receive("esp32/v2/state",state(2,False,{"temperature":10}))
        self.assertEqual(self.b.modern["esp32"].values["temperature"],10)
        self.assertIsNone(self.b.receive("esp32/v2/state",state(2,False,{"temperature":20})))
        event = self.b.receive("esp32/v2/state",state(4,False,{"temperature":20}))
        self.assertEqual(event[0],"snapshot_required")
        self.assertEqual(self.b.modern["esp32"].values,{})
        with self.assertRaises(ProtocolError):
            self.b.command("esp32","relay_7",100)
        self.b.receive("esp32/v2/state",state(5))
        self.assertTrue(self.b.modern["esp32"].ready)

    def test_boot_change_and_old_state(self):
        self.report()
        self.b.receive("esp32/v2/capabilities",caps("boot2"))
        self.assertIsNone(self.b.receive("esp32/v2/state",state(2)))
        self.assertFalse(self.b.modern["esp32"].ready)
        self.b.receive("esp32/v2/state",state(session="boot2"))
        self.assertTrue(self.b.modern["esp32"].ready)

    def test_disconnect_and_reconnect(self):
        self.report()
        self.b.disconnect()
        self.assertIsNone(self.b.receive("esp32/v2/state",state(2)))
        with self.assertRaises(ProtocolError):
            self.b.command("esp32","relay_7",100)
        requests = self.b.connect()
        self.assertTrue(all(t.endswith(("/Discovery","/v2/request")) for t,_ in requests))
        self.assertFalse(self.b.modern["esp32"].ready)
        self.assertIsNone(self.b.receive("esp32/v2/state",state(1)))
        self.assertIsNone(self.b.receive("esp32/v2/state",state(2)))
        self.b.receive("esp32/v2/capabilities",caps())
        self.b.receive("esp32/v2/state",state(2))
        self.assertTrue(self.b.modern["esp32"].ready)

    def test_retained_ignored(self):
        self.assertIsNone(self.b.receive("esp32/v2/capabilities",caps(),retained=True))
        self.assertEqual(self.b.modern["esp32"].channels,{})
        self.report()
        self.b.receive("esp32/v2/state",state(2),retained=True)
        self.assertEqual(self.b.modern["esp32"].seq,1)

    def test_invalid_descriptors_and_commands(self):
        self.report()
        for key,v in [("temperature",10),("relay_7",1),("missing",0)]:
            with self.subTest(key=key), self.assertRaises(ProtocolError):
                self.b.command("esp32",key,v)
        with self.assertRaises(ProtocolError):
            self.b.receive("esp32/v2/capabilities",caps(bad={"label":"Bad","kind":"number","direction":"input","min":5,"max":4}))
        self.assertTrue(self.b.modern["esp32"].ready)

    def test_new_channels_and_units(self):
        extra = {"energy_kwh":{"label":"Energy","kind":"number","direction":"input",
                              "unit":"kWh","min":0,"max":1000000}}
        self.b.receive("esp32/v2/capabilities",caps(**extra))
        self.b.receive("esp32/v2/state",state(values={"temperature":-5,"relay_7":0,"energy_kwh":123.45}))
        self.assertEqual(self.b.modern["esp32"].channels["energy_kwh"].unit,"kWh")
        self.assertEqual(self.b.modern["esp32"].values["energy_kwh"],123.45)

    def test_future_version_rejected(self):
        with self.assertRaises(ProtocolError):
            self.b.receive("esp32/v2/capabilities",'{"version":3,"session":"boot1","channels":{}}')
        self.assertEqual(self.b.modern["esp32"].channels,{})


if __name__ == "__main__":
    unittest.main()
