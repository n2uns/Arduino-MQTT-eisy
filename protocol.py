"""Transport-independent legacy ISYarduino MQTT protocol, version 0.1.0."""
from dataclasses import dataclass, field
from hashlib import sha256
import json
import math

DRIVERS = {
    f"{kind}{i}": f"GV{base+i-1}"
    for kind, base in (("DI", 0), ("DO", 5), ("AI", 11), ("AO", 16))
    for i in range(1, 6)
}
MAX_PAYLOAD = 8192


class ProtocolError(ValueError):
    """A message or configuration is invalid."""


def validate_topic(topic):
    if (not isinstance(topic, str) or not topic or topic != topic.strip()
            or any(c in topic for c in "+#\x00") or topic.endswith("/")):
        raise ProtocolError("Invalid MQTT device topic")
    return topic


def address_for(topic):
    return "a" + sha256(validate_topic(topic).encode()).hexdigest()[:12]


def _reject_constant(value):
    raise ProtocolError("Non-finite JSON number")


def decode(payload):
    if not isinstance(payload, (str, bytes)) or len(payload) > MAX_PAYLOAD:
        raise ProtocolError("Invalid or oversized payload")
    try:
        return json.loads(payload, parse_constant=_reject_constant)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ProtocolError("Invalid JSON") from exc


def value_for(channel, value):
    if channel not in DRIVERS or type(value) not in (int, float):
        raise ProtocolError("Invalid channel or numeric value")
    if channel.startswith("D"):
        if value not in (0, 100):
            raise ProtocolError("Digital values must be 0 or 100")
        return int(value)
    if not 0 <= value <= 100000 or not math.isfinite(value):
        raise ProtocolError("Analog value outside legacy profile range")
    return float(value)


@dataclass
class Device:
    topic: str
    labels: dict = field(default_factory=dict)
    values: dict = field(default_factory=dict)

    @property
    def address(self):
        return address_for(self.topic)


class Registry:
    """Explicit allowlist; each topic has independent discovery and status."""

    def __init__(self, topics):
        self.devices = {}
        self.routes = {}
        addresses = set()
        for topic in topics:
            topic = validate_topic(topic)
            dev = Device(topic)
            if topic in self.devices or dev.address in addresses:
                raise ProtocolError("Duplicate topic or node address")
            addresses.add(dev.address)
            self.devices[topic] = dev
            for suffix in ("Discovery", "status"):
                self.routes[f"{topic}/{suffix}"] = (dev, suffix)

    def subscriptions(self):
        return tuple(self.routes)

    def discovery_requests(self):
        return [(f"{topic}/Discovery", "1") for topic in self.devices]

    def receive(self, topic, payload):
        route = self.routes.get(topic)
        if route is None:
            return None
        dev, suffix = route
        obj = decode(payload)
        if suffix == "Discovery" and type(obj) is int and obj == 1:
            return None  # Ignore our own discovery request.
        if not isinstance(obj, dict):
            raise ProtocolError("Expected a JSON object")
        if suffix == "Discovery":
            labels = {}
            for channel, label in obj.items():
                if channel not in DRIVERS:
                    raise ProtocolError("Unknown discovery channel")
                if (not isinstance(label, str) or not label.strip()
                        or len(label) > 120 or any(ord(c) < 32 for c in label)):
                    raise ProtocolError("Invalid channel label")
                labels[channel] = label
            if not labels:
                raise ProtocolError("Empty discovery")
            dev.labels = labels
            dev.values = {k: v for k, v in dev.values.items() if k in labels}
            return ("discovery", dev.address, dict(labels))
        # No status is fabricated for channels that never reported.
        if not dev.labels:
            return None
        updates = {k: value_for(k, v) for k, v in obj.items() if k in dev.labels}
        dev.values.update(updates)
        return ("status", dev.address, {DRIVERS[k]: v for k, v in updates.items()})

    def command(self, topic, channel, value):
        dev = self.devices.get(topic)
        if dev is None or channel not in dev.labels or channel[:2] not in ("DO", "AO"):
            raise ProtocolError("Output not discovered on configured device")
        valid = value_for(channel, value)
        return f"{topic}/cmd", json.dumps({channel: valid}, separators=(",", ":"))
