#!/usr/bin/env python3
"""Arduino MQTT eisy plugin entry point."""
import udi_interface
from controller import Controller
from version import ud_plugin_version

if __name__ == "__main__":
    poly = udi_interface.Interface([])
    poly.start(ud_plugin_version)
    controller = Controller(poly)
    poly.ready()
    try:
        poly.runForever()
    finally:
        controller.shutdown()
