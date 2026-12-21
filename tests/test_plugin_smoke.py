"""Single offline integration smoke test using fake UDI/Paho interfaces.

The fakes verify plugin wiring, not actual broker or installed IoX behavior.
"""
import copy
import importlib
import logging
import sys
import types
import unittest
from unittest.mock import patch


class FakeNode:
    def __init__(self,poly,parent,address,name):
        self.poly,self.primary,self.address,self.name=poly,parent,address,name
        self.drivers=copy.deepcopy(self.drivers)
    def setDriver(self,key,value,*args):
        next(x for x in self.drivers if x["driver"]==key)["value"]=value
    def getDriver(self,key):
        return next(x["value"] for x in self.drivers if x["driver"]==key)


class FakePoly:
    START,STOP,CUSTOMPARAMS,CONFIGDONE,POLL,DISCOVER=range(6)
    def __init__(self):
        self.Notices={}
        self.nodes={}
    def subscribe(self,*args): pass
    def addNode(self,node,**kw): self.nodes[node.address]=node
    def getNodes(self): return self.nodes
    def getValidName(self,name): return name
    def updateProfile(self): pass
    def setCustomParamsDoc(self): pass
    def stop(self): pass


class FakeClient:
    def __init__(self,*args,**kw):
        self.sent=[]
        self.connected=False
    def reconnect_delay_set(self,*args): pass
    def max_queued_messages_set(self,*args): pass
    def connect_async(self,*args): pass
    def loop_start(self): pass
    def loop_stop(self): pass
    def is_connected(self): return self.connected
    def subscribe(self,topics): return 0,42
    def publish(self,topic,payload,**kw):
        self.sent.append((topic,payload,kw))
        return types.SimpleNamespace(rc=0)
    def disconnect(self):
        self.connected=False


class PluginSmoke(unittest.TestCase):
    def test_discovery_feedback_and_output(self):
        udi=types.ModuleType("udi_interface")
        udi.Node=FakeNode;udi.LOGGER=logging.getLogger("smoke")
        paho=types.ModuleType("paho");paho.__path__=[]
        pkg=types.ModuleType("paho.mqtt");pkg.__path__=[]
        mqtt=types.ModuleType("paho.mqtt.client")
        mqtt.Client=FakeClient;mqtt.CallbackAPIVersion=types.SimpleNamespace(VERSION2=2)
        mqtt.MQTTv311=4;mqtt.MQTT_ERR_SUCCESS=0
        paho.mqtt=pkg;pkg.client=mqtt
        with patch.dict(sys.modules,{"udi_interface":udi,"paho":paho,
                                      "paho.mqtt":pkg,"paho.mqtt.client":mqtt}):
            ctrl=importlib.import_module("controller").Controller(FakePoly())
            ctrl.start()
            ctrl.parameters({"devices":'[{"topic":"bench","protocol":2,"outputs_enabled":true}]'})
            ctrl.config_done()
            transport=ctrl.transport;client=transport.client
            client.connected=True
            reason=types.SimpleNamespace(is_failure=False)
            transport.on_connect(client,None,None,reason,None)
            transport.on_subscribe(client,None,42,[reason],None)
            def receive(topic,payload):
                transport.on_message(client,None,types.SimpleNamespace(topic=topic,payload=payload.encode(),retain=False))
            receive("bench/v2/capabilities",'{"version":2,"session":"boot","channels":{"relay":{"label":"Bench relay","kind":"binary","direction":"output"}}}')
            receive("bench/v2/state",'{"version":2,"session":"boot","seq":1,"full":true,"values":{"relay":0}}')
            node=ctrl.channel_nodes["bench","relay"]
            self.assertEqual(node.getDriver("ST"),1)
            self.assertEqual(node.getDriver("GV0"),0)
            node.set_value({"value":"100"})
            self.assertEqual(client.sent[-1][0],"bench/v2/command")
            self.assertFalse(client.sent[-1][2]["retain"])
            self.assertEqual(node.getDriver("GV0"),0)
            receive("bench/v2/state",'{"version":2,"session":"boot","seq":2,"full":false,"values":{"relay":100}}')
            self.assertEqual(node.getDriver("GV0"),100)
            transport.on_disconnect(client,None,None,reason,None)
            self.assertEqual(node.getDriver("ST"),0)
            ctrl.shutdown()


if __name__ == "__main__":
    unittest.main()
