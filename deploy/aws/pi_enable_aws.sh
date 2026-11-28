#!/usr/bin/env bash
# Turn on AWS for EchinoAI. Run ON THE PI, from the repo folder, after deploy/aws/setup_aws.sh ran in CloudShell:
#
#   bash deploy/aws/pi_enable_aws.sh          asks for bucket, access key ID, secret (hidden), region
#   bash deploy/aws/pi_enable_aws.sh --off    back to Pi-only (keys stay in the file, nothing is uploaded)
#
# Writes /etc/echinoai/aws.env (readable only by you), tells the EchinoAI service to load it, installs boto3,
# restarts the service and tests the bucket + table. Nothing else on the Pi changes.
set -euo pipefail
APP_DIR="${APP_DIR:-$HOME/EchinoAI}"
ENV_FILE=/etc/echinoai/aws.env
DROPIN=/etc/systemd/system/echinoai-api.service.d/aws.conf
cd "$APP_DIR"

if [ "${1:-}" = "--off" ]; then
  [ -f "$ENV_FILE" ] && sudo sed -i 's/^ECHINOAI_AWS=.*/ECHINOAI_AWS=0/' "$ENV_FILE"
  sudo systemctl restart echinoai-api.service
  echo "AWS off. Cases stay on the Pi. Turn back on: sudo sed -i 's/^ECHINOAI_AWS=.*/ECHINOAI_AWS=1/' $ENV_FILE && sudo systemctl restart echinoai-api"
  exit 0
fi

# The Pi has no clock battery: AWS rejects requests if the time is off by more than 15 minutes.
timedatectl show -p NTPSynchronized --value 2>/dev/null | grep -q yes || \
  echo "NOTE: the clock is not synced yet (timedatectl). AWS uploads will wait until it is."

BUCKET="${ECHINOAI_S3_BUCKET:-}"; KEY="${AWS_ACCESS_KEY_ID:-}"; SECRET="${AWS_SECRET_ACCESS_KEY:-}"
[ -n "$BUCKET" ] || read -rp "S3 bucket (from setup_aws.sh, e.g. echinoai-cases-123456789012): " BUCKET
[ -n "$KEY" ]    || read -rp "Access key ID (AKIA...): " KEY
[ -n "$SECRET" ] || { read -rsp "Secret access key (hidden while typing): " SECRET; echo; }
REGION="${AWS_REGION:-ap-southeast-2}"   # hackathon account: only Sydney is allowed
TABLE="${ECHINOAI_DDB_TABLE:-echinoai-signoffs}"
SITE="${ECHINOAI_SITE:-pi-1}"

sudo mkdir -p /etc/echinoai
sudo install -m 600 -o "$USER" -g "$USER" /dev/null "$ENV_FILE"
cat > "$ENV_FILE" <<EOF
# EchinoAI -> AWS (written by deploy/aws/pi_enable_aws.sh). Keep private: chmod 600, never commit.
ECHINOAI_AWS=1
AWS_REGION=$REGION
ECHINOAI_S3_BUCKET=$BUCKET
ECHINOAI_DDB_TABLE=$TABLE
ECHINOAI_SITE=$SITE
ECHINOAI_S3_SEND_PDF=1
AWS_ACCESS_KEY_ID=$KEY
AWS_SECRET_ACCESS_KEY=$SECRET
EOF
echo "== settings saved in $ENV_FILE (only $USER can read it)"

echo "== boto3 (AWS library for Python)"
./.venv/bin/pip install -q "boto3>=1.34"

echo "== EchinoAI service loads the settings"
sudo mkdir -p "$(dirname "$DROPIN")"
printf "[Service]\nEnvironmentFile=%s\n" "$ENV_FILE" | sudo tee "$DROPIN" >/dev/null
sudo systemctl daemon-reload
sudo systemctl restart echinoai-api.service

echo "== test: write a heartbeat to S3, read the DynamoDB table"
( set -a; . "$ENV_FILE"; set +a; ./.venv/bin/python -m echostage.cloud check )

sleep 4
echo "== server says:"
curl -s localhost:8000/api/cloud; echo
echo
echo "AWS is on. Every sign-off now also goes to DynamoDB ($TABLE) and S3 ($BUCKET), in the background."
echo "Check:   curl localhost:8000/api/cloud            (pending = cases waiting to upload)"
echo "Latest:  curl localhost:8000/api/cloud/signoffs"
echo "Nightly backups (02:30) now also go to s3://$BUCKET/backups/$SITE/"
