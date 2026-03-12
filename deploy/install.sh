#!/usr/bin/env bash
# Deploy dotfi to a VPS.
# Run as root or with sudo from the repo root.
#
# Configure via environment variables:
#   DOTFI_USER — system user (default: current user)
#   DOTFI_DIR  — install directory (default: /home/$DOTFI_USER/dotfi)
#   DOTFI_REPO — git clone URL (optional)

set -euo pipefail

APP_USER="${DOTFI_USER:-$(whoami)}"
APP_DIR="${DOTFI_DIR:-/home/${APP_USER}/dotfi}"
SYSTEMD_DIR=/etc/systemd/system
VENV="$APP_DIR/.venv"

echo "=== dotfi deploy ==="
echo "User: $APP_USER"
echo "Dir:  $APP_DIR"

# ── 1. Clone or pull repo
if [ -n "${DOTFI_REPO:-}" ]; then
    if [ ! -d "$APP_DIR/.git" ]; then
        sudo -u "$APP_USER" git clone "$DOTFI_REPO" "$APP_DIR"
    else
        sudo -u "$APP_USER" git -C "$APP_DIR" pull
    fi
fi

# ── 2. Python venv + deps
if [ ! -d "$VENV" ]; then
    sudo -u "$APP_USER" python3 -m venv "$VENV"
fi
sudo -u "$APP_USER" "$VENV/bin/pip" install -U pip -q
sudo -u "$APP_USER" "$VENV/bin/pip" install -e "$APP_DIR" -q

# ── 3. Scripts
chmod +x "$APP_DIR/scripts/"*.sh 2>/dev/null || true

# ── 4. Alembic migrations
echo "Running migrations..."
sudo -u "$APP_USER" bash -c "cd $APP_DIR && $VENV/bin/alembic upgrade head"

# ── 5. Systemd units (replace placeholder paths)
echo "Installing systemd units..."
for f in "$APP_DIR/deploy/systemd/"*.service "$APP_DIR/deploy/systemd/"*.timer; do
    [ -f "$f" ] || continue
    sed \
        -e "s|/home/deploy/dotfi|${APP_DIR}|g" \
        -e "s|User=deploy|User=${APP_USER}|g" \
        "$f" > "$SYSTEMD_DIR/$(basename "$f")"
done

systemctl daemon-reload

for svc in dotfi-api dotfi-bot; do
    systemctl enable --now "$svc"
    echo "  + $svc"
done

for timer in dotfi-worker dotfi-droplist dotfi-cfaudit dotfi-renewal dotfi-certcheck; do
    systemctl enable --now "${timer}.timer"
    echo "  + ${timer}.timer"
done

echo ""
echo "=== Deploy complete ==="
systemctl is-active dotfi-api dotfi-bot || true
echo "Logs:   journalctl -u dotfi-api -f"
echo "Timers: systemctl list-timers 'dotfi-*'"
