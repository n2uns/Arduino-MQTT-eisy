"""IoX integration using static node types and dynamic per-device channel nodes."""
from hashlib import sha256
from threading import RLock
import udi_interface
from protocol import DRIVERS, ProtocolError, address_for
from bridge import Channel
from config import parse_settings
from transport import MqttTransport

LOG = udi_interface.LOGGER
VALID = {"driver":"ST","value":0,"uom":25}
DISPLAY_LIMIT = 1000000


def channel_address(topic,key):
    return "c" + sha256((topic+"\x00"+key).encode()).hexdigest()[:12]


class DeviceNode(udi_interface.Node):
    id = "amdevice"
    drivers = [VALID.copy()]

    def __init__(self, controller, topic):
        self.owner = controller
        self.topic = topic
        super().__init__(controller.poly, address_for(topic), address_for(topic),
                         controller.poly.getValidName(topic) or "Arduino")

    def query(self, command=None):
        self.owner.request(self.topic)

    commands = {"QUERY":query}


class ChannelNode(udi_interface.Node):
    def __init__(self, controller, topic, key, spec):
        self.owner = controller
        self.topic, self.key, self.spec = topic,key,spec
        self.id = ("am" + ("bin" if spec.kind=="binary" else "num")
                   + ("out" if spec.direction=="output" else "in"))
        self.drivers = [VALID.copy(),{"driver":"GV0","value":0,
                                     "uom":78 if spec.kind=="binary" else 56}]
        label = spec.label + (" ["+spec.unit+"]" if spec.unit else "")
        super().__init__(controller.poly,address_for(topic),channel_address(topic,key),
                         controller.poly.getValidName(label) or key)

    def query(self, command=None):
        self.owner.request(self.topic)

    def set_value(self, command):
        try:
            raw = float(command["value"])
            self.owner.command(self.topic,self.key,raw)
        except (ProtocolError, ValueError, KeyError, TypeError) as exc:
            LOG.warning("Output blocked: %s", exc)

    commands = {"QUERY":query}

    def report_value(self,value):
        if not -DISPLAY_LIMIT <= value <= DISPLAY_LIMIT:
            self.setDriver("ST",0,True,True)
            return False
        self.setDriver("GV0",value,True,True)
        self.setDriver("ST",1,True,True)
        return True


class OutputNode(ChannelNode):
    commands = {"QUERY":ChannelNode.query,"SET":ChannelNode.set_value}


class Controller(udi_interface.Node):
    id = "amcontroller"
    drivers = [VALID.copy(),{"driver":"GV0","value":0,"uom":25}]

    def __init__(self, poly):
        super().__init__(poly,"controller","controller","Arduino MQTT")
        self.lock = RLock()
        self.config_lock = RLock()
        self.transport = None
        self.params = {}
        self.started = False
        self.config_ready = False
        self.settings = None
        self.device_nodes = {}
        self.channel_nodes = {}
        poly.subscribe(poly.START,self.start,self.address)
        poly.subscribe(poly.STOP,self.stop)
        poly.subscribe(poly.CUSTOMPARAMS,self.parameters)
        poly.subscribe(poly.CONFIGDONE,self.config_done)
        poly.subscribe(poly.POLL,self.poll)
        poly.subscribe(poly.DISCOVER,self.discover)
        poly.addNode(self,conn_status="ST")

    def start(self):
        self.poly.setCustomParamsDoc()
        self.poly.updateProfile()
        self.started = True
        for address,node in list(self.poly.getNodes().items()):
            if address != self.address and hasattr(node,"setDriver"):
                node.setDriver("ST",0,True,True)
        if self.config_ready:
            self.configure()

    def config_done(self):
        self.config_ready = True
        if self.started:
            self.configure()

    def parameters(self,params):
        self.params = dict(params or {})
        if self.started and self.config_ready:
            self.configure()

    def configure(self):
        with self.config_lock:
            self._configure()

    def _configure(self):
        # Do not hold the controller lock while stopping Paho's callback thread.
        try:
            settings = parse_settings(self.params)
        except ProtocolError as exc:
            self.shutdown()
            self.poly.Notices["mqtt_config"] = str(exc)
            return
        if self.transport and self.settings == settings:
            return
        with self.lock:
            old = self.transport
            self.transport = None
        if old:
            old.stop()
        try:
            transport = MqttTransport(settings,self,LOG)
            with self.lock:
                self.transport = transport
                self.settings = settings
            self.poly.Notices.clear()
            transport.start()
        except ProtocolError as exc:
            self.poly.Notices["mqtt_config"] = str(exc)
        except Exception:
            LOG.error("Unable to start MQTT transport; check broker/TLS settings")
            self.poly.Notices["mqtt_config"] = "Unable to start MQTT transport."

    def broker(self,connected):
        self.setDriver("GV0",int(connected),True,True)
        if not connected:
            for node in list(self.device_nodes.values())+list(self.channel_nodes.values()):
                node.setDriver("ST",0,True,True)

    def stale(self,topic):
        device = self.device_nodes.get(topic)
        if device:
            device.setDriver("ST",0)
        for (base,key),node in self.channel_nodes.items():
            if base == topic:
                node.setDriver("ST",0)

    def event(self,topic,protocol,event):
        kind,address,body = event
        if kind in ("discovery","capabilities"):
            if topic not in self.device_nodes:
                node = DeviceNode(self,topic)
                self.device_nodes[topic] = node
                self.poly.addNode(node)
                node.setDriver("ST",0,True,True)
            specs = body if protocol==2 else {
                key:Channel(label,"binary" if key[0]=="D" else "number",
                            "output" if key[1]=="O" else "input",
                            "",0,100 if key[0]=="D" else 100000)
                for key,label in body.items()}
            for (base,key),node in list(self.channel_nodes.items()):
                if base==topic and key not in specs:
                    node.setDriver("ST",0)
            for key,spec in specs.items():
                existing = self.channel_nodes.get((topic,key))
                if existing and existing.spec == spec:
                    continue
                # Direction/type changes require explicit operator removal/re-add.
                if existing and (existing.spec.kind,existing.spec.direction)!=(spec.kind,spec.direction):
                    existing.setDriver("ST",0)
                    self.poly.Notices["profile_change"] = "Channel type changed; review nodes before enabling outputs."
                    continue
                node = (OutputNode if spec.direction=="output" else ChannelNode)(self,topic,key,spec)
                self.channel_nodes[(topic,key)] = node
                self.poly.addNode(node,rename=existing is not None)
                node.setDriver("ST",0,True,True)
            if protocol==2:
                self.stale(topic)
        elif kind=="snapshot_required":
            self.stale(topic)
        elif kind in ("status","state"):
            reverse = {v:k for k,v in DRIVERS.items()}
            values = {reverse[k]:v for k,v in body.items()} if protocol==1 else body
            if topic in self.device_nodes:
                self.device_nodes[topic].setDriver("ST",1)
            for key,value in values.items():
                node = self.channel_nodes.get((topic,key))
                if node:
                    # Never report using an old node type after incompatible rediscovery.
                    dev = self.transport.bridge.modern.get(topic) if self.transport else None
                    if protocol==2 and dev and dev.channels.get(key)!=node.spec:
                        continue
                    if protocol==1 and node.spec.kind != ("binary" if key[0]=="D" else "number"):
                        continue
                    node.report_value(value)

    def request(self,topic):
        transport = self.transport
        if transport:
            transport.request(topic)

    def command(self,topic,key,value):
        transport = self.transport
        if not transport:
            raise ProtocolError("Broker not configured")
        node = self.channel_nodes.get((topic,key))
        if not node or node.getDriver("ST")!=1:
            raise ProtocolError("Node data unknown or stale")
        with transport.lock:
            dev = transport.bridge.modern.get(topic)
            if dev and dev.channels.get(key)!=node.spec:
                raise ProtocolError("Channel type changed; review required")
            if not dev and (key not in DRIVERS or node.spec.direction != "output"):
                raise ProtocolError("Channel unavailable")
            transport.command(topic,key,value)

    def poll(self,polltype):
        transport = self.transport
        if transport:
            transport.poll()

    def discover(self,command=None):
        transport = self.transport
        if transport:
            transport.discover()

    def shutdown(self):
        with self.lock:
            transport = self.transport
            self.transport = None
        if transport:
            transport.stop()

    def stop(self):
        self.started = False
        self.shutdown()
        self.poly.stop()

    commands = {"DISCOVER":discover,"QUERY":discover}
