#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/.."
case "${1:-}" in
  install|update)
    if [ "$1" = install ]; then "${PYTHON:-python3}" -m venv .venv; else .venv/bin/python -m empire.host offline; fi
    .venv/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements.txt
    .venv/bin/python -m pip check
    exec .venv/bin/python -m empire.host init ;;
  enable)
    case "$PWD" in *[!a-zA-Z0-9_./-]*) echo "Usa una ruta sencilla sin espacios"; exit 1;; esac
    mkdir -p "$HOME/.config/systemd/user"
    cat > "$HOME/.config/systemd/user/resale.service" <<UNIT
[Unit]
Description=Resale Empire personal
StartLimitBurst=3
StartLimitIntervalSec=3600
[Service]
WorkingDirectory=$PWD
ExecStart=$PWD/.venv/bin/python -m empire.host run
ExecStop=$PWD/.venv/bin/python -m empire.host stop
TimeoutStopSec=45
Restart=on-failure
RestartSec=60
UMask=0077
NoNewPrivileges=true
[Install]
WantedBy=default.target
UNIT
    systemctl --user daemon-reload
    systemctl --user enable --now resale.service ;;
  disable|uninstall)
    systemctl --user disable --now resale.service
    rm -f "$HOME/.config/systemd/user/resale.service"
    systemctl --user daemon-reload ;;
  *) exec .venv/bin/python -m empire.host "$@" ;;
esac
