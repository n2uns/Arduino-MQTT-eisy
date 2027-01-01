#!/usr/bin/env python3
"""Arduino MQTT eisy plugin entry point."""
import sys
from pathlib import Path

# Manual local-plugin registration does not install Python dependencies.
# Read our private dependencies without changing system Python.
sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))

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
