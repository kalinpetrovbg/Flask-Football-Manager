#!/usr/bin/env bash
set -euo pipefail
# Run as ec2-user, not root. Enable user-service lingering separately.
[[ "$(id -un)" == "ec2-user" ]]
test -f /opt/pythonmanager/.env
chmod 600 /opt/pythonmanager/.env
here=$(cd -- "$(dirname -- "$0")" && pwd)
install -d -m 700 "$HOME/.local/bin" "$HOME/.config/systemd/user"
install -m 700 "$here/deploy.sh" "$HOME/.local/bin/pythonmanager-deploy"
for unit in pythonmanager.service pythonmanager-deploy.service pythonmanager-deploy.timer; do
    install -m 644 "$here/$unit" "$HOME/.config/systemd/user/$unit"
done
systemctl --user daemon-reload
systemctl --user enable --now pythonmanager-deploy.timer
