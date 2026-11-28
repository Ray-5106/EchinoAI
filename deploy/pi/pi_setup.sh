#!/usr/bin/env bash
# EchinoAI - Raspberry Pi 4 = the whole backend (64-bit Raspberry Pi OS Bookworm).
# Run ON THE PI:   bash deploy/pi/pi_setup.sh          (or: curl/scp this file over and run it)
#
# Installs:  EchinoAI API (FastAPI, port 8000, starts on boot, also serves the website)
#            Tailscale Funnel = fixed public https link for the phone app + website
# Optional:  CT image model (torch, ~1-2 s per image on a Pi 4)  ->  WITH_TORCH=1 bash deploy/pi/pi_setup.sh
set -e

APP_DIR="$HOME/EchinoAI"
REPO="https://github.com/Ray-5106/EchinoAI.git"
BRANCH="${BRANCH:-web}"

if [ "$(dpkg --print-architecture)" != "arm64" ]; then
  echo "WARNING: this is not 64-bit Raspberry Pi OS. The app works, but the CT image model (torch) will not install."
fi

echo "== 1/5  System packages"
sudo apt-get update -y
sudo apt-get install -y git python3-venv python3-pip

echo "== 2/5  Get the code (branch $BRANCH)"
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" fetch origin && git -C "$APP_DIR" checkout "$BRANCH" && git -C "$APP_DIR" pull
else
  echo "Repo is private: username = Ray-5106, password = a GitHub token (Settings > Developer settings > Tokens)"
  git clone -b "$BRANCH" "$REPO" "$APP_DIR"
fi

echo "== 3/5  Python env + train the model once"
cd "$APP_DIR"
python3 -m venv .venv
./.venv/bin/pip install --upgrade pip
./.venv/bin/pip install -r requirements.txt -r server/requirements.txt
if [ "${WITH_TORCH:-0}" = "1" ]; then
  ./.venv/bin/pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
fi
./.venv/bin/python eval.py

echo "== 4/5  EchinoAI API on boot (port 8000)"
sudo tee /etc/systemd/system/echinoai-api.service >/dev/null <<UNIT
[Unit]
Description=EchinoAI API + website
After=network-online.target
Wants=network-online.target

[Service]
User=$USER
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/.venv/bin/uvicorn server.api:app --host 0.0.0.0 --port 8000 --workers 1
Restart=always

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable --now echinoai-api.service

echo "== nightly backup of learned memory (02:30, keeps 14; also to a USB stick if plugged in)"
chmod +x "$APP_DIR/deploy/pi/backup.sh"
( crontab -l 2>/dev/null | grep -v 'deploy/pi/backup.sh'; echo "30 2 * * * APP_DIR=$APP_DIR bash $APP_DIR/deploy/pi/backup.sh >> $HOME/echinoai_backup.log 2>&1" ) | crontab -
# fewer SD card writes: keep system logs in RAM (journald volatile, capped)
sudo mkdir -p /etc/systemd/journald.conf.d
printf "[Journal]\nStorage=volatile\nRuntimeMaxUse=50M\n" | sudo tee /etc/systemd/journald.conf.d/echinoai.conf >/dev/null
sudo systemctl restart systemd-journald || true

echo "== 5/5  Fixed public https link (Tailscale Funnel)"
if ! command -v tailscale >/dev/null; then
  curl -fsSL https://tailscale.com/install.sh | sh
fi
echo "If a login link appears below, open it on your laptop and sign in (free account)."
sudo tailscale up || true
sudo tailscale funnel --bg 8000 || echo "Funnel not enabled yet: approve it in the Tailscale admin page it links to, then run: sudo tailscale funnel --bg 8000"

IP=$(hostname -I | awk '{print $1}')
echo
echo "Same Wi-Fi (offline mode):   http://$IP:8000        API docs: http://$IP:8000/docs"
echo "Public link:                 $(tailscale funnel status 2>/dev/null | grep -o 'https://[^ ]*' | head -1)"
echo "Check health:                curl http://localhost:8000/api/health"
