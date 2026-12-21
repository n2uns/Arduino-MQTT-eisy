import unittest
from protocol import Registry, ProtocolError, DRIVERS


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.r = Registry(["shed", "sonoff"])
        self.r.receive("shed/Discovery", '{"AI1":"Battery voltage","DO1":"Power","AO5":"Setpoint"}')
        self.r.receive("sonoff/Discovery", '{"DI1":"Button","DO1":"Relay"}')

    def test_discovery_topics_and_echo(self):
        self.assertEqual(self.r.discovery_requests(), [("shed/Discovery", "1"), ("sonoff/Discovery", "1")])
        self.assertIsNone(self.r.receive("shed/Discovery", "1"))
        self.assertIsNone(self.r.receive("unknown/Discovery", "{}"))
        self.assertIsNone(self.r.receive("shed/discovery", "{}"))

    def test_device_isolation(self):
        self.assertNotEqual(self.r.devices["shed"].address, self.r.devices["sonoff"].address)
        self.r.receive("shed/status", '{"DO1":100,"AI1":58.39}')
        self.r.receive("sonoff/status", '{"DO1":0}')
        self.assertEqual(self.r.devices["shed"].values, {"DO1":100,"AI1":58.39})
        self.assertEqual(self.r.devices["sonoff"].values, {"DO1":0})

    def test_driver_mapping(self):
        self.assertEqual(DRIVERS["DI1"], "GV0")
        self.assertEqual(DRIVERS["DO5"], "GV9")
        self.assertEqual(DRIVERS["AI5"], "GV15")
        self.assertEqual(DRIVERS["AO5"], "GV20")
        self.assertEqual(self.r.receive("shed/status", '{"AI1":58.39,"AO5":22.5}')[2],
                         {"GV11":58.39,"GV20":22.5})

    def test_command_routes(self):
        self.assertEqual(self.r.command("shed", "DO1", 100), ("shed/cmd", '{"DO1":100}'))
        self.assertEqual(self.r.command("sonoff", "DO1", 0), ("sonoff/cmd", '{"DO1":0}'))
        self.assertEqual(self.r.command("shed", "AO5", 58.39), ("shed/cmd", '{"AO5":58.39}'))
        self.assertEqual(self.r.devices["shed"].values, {})

    def test_reject_commands(self):
        for topic, key, value in [("shed","AI1",1),("shed","DO2",100),("shed","DO1",1),
                                  ("sonoff","DO1",True),("shed","AO5",float("nan")),
                                  ("unknown","DO1",100)]:
            with self.subTest(topic=topic,key=key,value=value), self.assertRaises(ProtocolError):
                self.r.command(topic,key,value)

    def test_bad_payload_atomic(self):
        for payload in ['{"AI1":4,"DO1":7}', '{"AI1":NaN}', '[]', '{oops}', '{"AI1":"4"}']:
            with self.subTest(payload=payload), self.assertRaises(ProtocolError):
                self.r.receive("shed/status", payload)
        self.assertEqual(self.r.devices["shed"].values, {})

    def test_unreported_values_stay_unknown(self):
        r = Registry(["new"])
        self.assertIsNone(r.receive("new/status", '{"DO1":0}'))
        r.receive("new/Discovery", '{"DO1":"Relay"}')
        self.assertEqual(r.devices["new"].values, {})

    def test_rediscovery(self):
        self.r.receive("shed/status", '{"AI1":35,"DO1":0}')
        self.r.receive("shed/Discovery", '{"AI1":"New name"}')
        self.assertEqual(self.r.devices["shed"].values, {"AI1":35})
        self.assertEqual(self.r.devices["shed"].labels, {"AI1":"New name"})

    def test_stable_address(self):
        self.assertEqual(self.r.devices["shed"].address, Registry(["shed"]).devices["shed"].address)

    def test_invalid_configuration(self):
        for topics in [["shed","shed"],["#"],[""],["room/"]]:
            with self.subTest(topics=topics), self.assertRaises(ProtocolError):
                Registry(topics)


if __name__ == "__main__":
    unittest.main()
