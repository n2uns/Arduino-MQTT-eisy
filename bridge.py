"""Offline bridge for coexisting legacy and proposed ESP32 protocol v2.

No MQTT network or IoX dependencies. The host must serialize callbacks.
"""
from dataclasses import dataclass, field
import json
import math
import re
from protocol import Registry, ProtocolError, validate_topic, address_for, decode

CHANNEL_ID = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,31}\Z")
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")


def require(condition, message):
    if not condition:
        raise ProtocolError(message)


def string(value, limit):
    return (isinstance(value, str) and 0 < len(value) <= limit
            and value.strip() == value and not any(ord(c) < 32 for c in value))


def numeric(value):
    return type(value) in (int, float) and -1e12 <= value <= 1e12 and math.isfinite(value)


@dataclass(frozen=True)
class DeviceConfig:
    topic: str
    protocol: int = 1
    outputs_enabled: bool = False

    def __post_init__(self):
        validate_topic(self.topic)
        require(type(self.protocol) is int and self.protocol in (1, 2), "Unsupported protocol")
        require(type(self.outputs_enabled) is bool, "Invalid output permission")


@dataclass(frozen=True)
class Channel:
    label: str
    kind: str
    direction: str
    unit: str = ""
    minimum: float = 0
    maximum: float = 100

    @classmethod
    def parse(cls, spec):
        require(isinstance(spec, dict), "Invalid channel descriptor")
        label, kind, direction = (spec.get(k) for k in ("label", "kind", "direction"))
        require(string(label, 120), "Invalid channel label")
        require(kind in ("binary", "number"), "Unsupported channel kind")
        require(direction in ("input", "output"), "Invalid channel direction")
        if kind == "binary":
            return cls(label, kind, direction, "", 0, 100)
        unit = spec.get("unit", "")
        lo, hi = spec.get("min"), spec.get("max")
        require(unit == "" or string(unit, 32), "Invalid unit")
        require(numeric(lo) and numeric(hi) and lo < hi, "Invalid range")
        return cls(label, kind, direction, unit, lo, hi)

    def validate(self, value):
        require(numeric(value), "Expected finite number")
        require(self.minimum <= value <= self.maximum, "Value outside range")
        if self.kind == "binary":
            require(value in (0, 100), "Binary value must be 0 or 100")
            return int(value)
        return float(value)


@dataclass
class ModernDevice:
    topic: str
    session: str = ""
    channels: dict = field(default_factory=dict)
    values: dict = field(default_factory=dict)
    seq: int = -1
    ready: bool = False
    capabilities_current: bool = False

    @property
    def address(self):
        return address_for(self.topic)

    def reset(self):
        self.values.clear()
        self.ready = False
        # Retain seq so replayed messages from the same boot cannot re-arm outputs.

    def receive(self, suffix, msg):
        require(isinstance(msg, dict) and type(msg.get("version")) is int
                and msg["version"] == 2, "Unsupported discovery or status version")
        session = msg.get("session")
        require(isinstance(session, str) and SESSION_ID.fullmatch(session), "Invalid session")
        if suffix == "capabilities":
            raw = msg.get("channels")
            require(isinstance(raw, dict) and 1 <= len(raw) <= 64, "Invalid channel count")
            parsed = {}
            for key, spec in raw.items():
                require(CHANNEL_ID.fullmatch(key), "Invalid channel identifier")
                parsed[key] = Channel.parse(spec)
            if session != self.session:
                self.seq = -1
            # Every capability refresh requires a new, complete snapshot.
            self.reset()
            self.session, self.channels = session, parsed
            self.capabilities_current = True
            return ("capabilities", self.address, dict(parsed))
        if not self.capabilities_current or not self.session or session != self.session:
            return None
        seq = msg.get("seq")
        require(type(seq) is int and 0 <= seq <= 2**63-1, "Invalid sequence")
        if seq <= self.seq:
            return None
        raw = msg.get("values")
        full = msg.get("full")
        require(type(full) is bool and isinstance(raw, dict), "Invalid state envelope")
        require(set(raw) <= set(self.channels), "Unknown state channel")
        parsed = {key: self.channels[key].validate(value) for key, value in raw.items()}
        if full:
            require(set(parsed) == set(self.channels), "Incomplete snapshot")
            self.values = parsed
            self.ready = True
        elif not self.ready or seq != self.seq + 1:
            # Require a fresh full snapshot after a gap; do not preserve stale state.
            self.reset()
            self.seq = seq
            return ("snapshot_required", self.address, {})
        else:
            self.values.update(parsed)
        self.seq = seq
        return ("state", self.address, dict(parsed))


class Bridge:
    """Route explicitly configured devices without protocol auto-downgrade."""

    def __init__(self, configs):
        self.configs = {}
        self.modern = {}
        self.routes = {}
        self.connected = False
        addresses = set()
        for cfg in configs:
            require(isinstance(cfg, DeviceConfig), "Invalid device configuration")
            address = address_for(cfg.topic)
            require(cfg.topic not in self.configs and address not in addresses, "Duplicate device")
            addresses.add(address)
            self.configs[cfg.topic] = cfg
            if cfg.protocol == 2:
                self.modern[cfg.topic] = ModernDevice(cfg.topic)
                for suffix in ("capabilities", "state"):
                    self.routes[f"{cfg.topic}/v2/{suffix}"] = (cfg.topic, suffix)
        self.legacy = Registry([c.topic for c in self.configs.values() if c.protocol == 1])
        require(not (set(self.routes) & set(self.legacy.subscriptions())), "Overlapping topics")

    def subscriptions(self):
        return self.legacy.subscriptions() + tuple(self.routes)

    def connect(self):
        # Clear state on every connection. Never replay an output command.
        self.disconnect()
        self.connected = True
        return self.legacy.discovery_requests() + [
            (f"{topic}/v2/request", '{"version":2,"request":"capabilities_and_snapshot"}')
            for topic in self.modern
        ]

    def disconnect(self):
        self.connected = False
        for dev in self.legacy.devices.values():
            dev.labels.clear()
            dev.values.clear()
        for dev in self.modern.values():
            dev.reset()
            dev.capabilities_current = False

    def receive(self, topic, payload, retained=False):
        if not self.connected or retained:
            return None
        route = self.routes.get(topic)
        if route:
            base, suffix = route
            return self.modern[base].receive(suffix, decode(payload))
        return self.legacy.receive(topic, payload)

    def command(self, topic, channel, value):
        cfg = self.configs.get(topic)
        require(self.connected and cfg is not None and cfg.outputs_enabled, "Outputs disabled")
        if cfg.protocol == 1:
            # Legacy has no liveness guarantee: permit only after explicit configuration.
            return self.legacy.command(topic, channel, value)
        dev = self.modern[topic]
        require(dev.ready, "Current snapshot required")
        spec = dev.channels.get(channel)
        require(spec is not None and spec.direction == "output", "Unknown or read-only channel")
        valid = spec.validate(value)
        return f"{topic}/v2/command", json.dumps(
            {"version": 2, "session": dev.session, "channel": channel, "value": valid},
            separators=(",", ":"))
