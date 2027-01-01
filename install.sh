#!/bin/sh
# Run as the plugin's unprivileged account, not with sudo.
set -eu
cd "$(dirname "$0")"
python3 -m pip install --target ./vendor -r requirements.txt
python3 -c "import main; print('Plugin imports OK')"
