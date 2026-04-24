#!/bin/sh

set -eu

PREFIX=${PREFIX:-"$HOME/.local"}
BIN_PATH="$PREFIX/bin/armbian-drcom"
LIB_DIR="$PREFIX/share/armbian-drcom"
SYSTEMD_DIR=${XDG_CONFIG_HOME:-"$HOME/.config"}/systemd/user
SERVICE_PATH="$SYSTEMD_DIR/armbian-drcom.service"

if command -v systemctl >/dev/null 2>&1; then
  systemctl --user disable --now armbian-drcom.service >/dev/null 2>&1 || true
fi

rm -f "$BIN_PATH"
rm -f "$LIB_DIR/drcom_login.py"
rm -f "$SERVICE_PATH"
rmdir "$LIB_DIR" 2>/dev/null || true

printf '%s\n' "Removed: $BIN_PATH"
printf '%s\n' "Removed payload directory if empty: $LIB_DIR"
printf '%s\n' "Removed service file: $SERVICE_PATH"
