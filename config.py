"""Fail-closed configuration; never log raw configuration."""
from dataclasses import dataclass
import json
from bridge import DeviceConfig, Bridge
from protocol import ProtocolError


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    username: str
    password: str
    tls: bool
    ca_file: str
    devices: tuple
    timeout: int


def boolean(value):
    if type(value) is bool:
        return value
    if isinstance(value, str) and value.lower() in ("true", "false"):
        return value.lower() == "true"
    raise ProtocolError("Expected true or false")


def parse_settings(params):
    host = str(params.get("mqtt_server") or "localhost").strip()
    if not host or any(c.isspace() for c in host):
        raise ProtocolError("Invalid broker host")
    try:
        port = int(params.get("mqtt_port") or 1883)
        timeout = int(params.get("state_timeout") or 45)
    except (TypeError, ValueError):
        raise ProtocolError("Invalid port or state timeout") from None
    if not 1 <= port <= 65535 or not 20 <= timeout <= 3600:
        raise ProtocolError("Port or state timeout outside range")
    tls = boolean(params.get("mqtt_tls", "false"))
    user = str(params.get("mqtt_user") or "")
    password = str(params.get("mqtt_password") or "")
    if password and not user:
        raise ProtocolError("Broker password requires username")
    raw = params.get("devices")
    try:
        if raw:
            data = json.loads(raw) if isinstance(raw, str) else raw
        elif params.get("mqtt_topic"):
            data = [{"topic":params["mqtt_topic"],"protocol":1}]
        else:
            data = []
        if not isinstance(data, list) or not 1 <= len(data) <= 32:
            raise ProtocolError("Configure 1–32 devices")
        devices = tuple(DeviceConfig(x["topic"], x.get("protocol",1),
                                     boolean(x.get("outputs_enabled",False))) for x in data)
        Bridge(devices)  # Validate unique topics and addresses.
    except (TypeError, KeyError, AttributeError, ValueError) as exc:
        if isinstance(exc, ProtocolError):
            raise
        raise ProtocolError("Invalid devices JSON") from None
    return Settings(host, port, user, password, tls,
                    str(params.get("mqtt_ca_file") or ""), devices, timeout)
