#!/usr/bin/env bash
# Run on the host, as the normal user (ubuntu), from the cloned repository:
#   deploy/install.sh
# Asks for the two things that must not live in the repository (the Telegram bot
# token and your numeric Telegram id), configures OpenClaw + OpenShell, and
# installs a systemd unit that keeps the services up across reboots.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"; cd "$REPO"
[ -f /var/lib/sunday-club-bootstrap.done ] || echo "note: bootstrap marker missing; continuing if the tools are installed"
for t in docker openclaw openshell python3; do command -v $t >/dev/null || { echo "missing: $t" >&2; exit 1; }; done
docker info >/dev/null 2>&1 || { echo "docker is not usable by $USER yet: log out and back in (docker group), then rerun" >&2; exit 1; }

ENVF="$HOME/.sunday-club/env"; mkdir -p "$HOME/.sunday-club"; chmod 700 "$HOME/.sunday-club"
if [ ! -s "$ENVF" ]; then
  read -r -s -p "Telegram bot token (input hidden): " TOKEN; echo
  umask 077; printf 'TELEGRAM_BOT_TOKEN=%s\n' "$TOKEN" > "$ENVF"; unset TOKEN
fi
if ! grep -q '^REQUESTY_API_KEY=' "$ENVF"; then
  read -r -s -p "Requesty API key for the model (input hidden; Enter to skip and use ChatGPT sign-in): " RKEY; echo
  [ -n "$RKEY" ] && printf 'REQUESTY_API_KEY=%s\n' "$RKEY" >> "$ENVF"; unset RKEY
fi
set -a; . "$ENVF"; set +a
if [ ! -f config/channel-identities.json ]; then
  read -r -p "Your numeric Telegram user id (the host): " OWNER
  [[ "$OWNER" =~ ^[0-9]+$ ]] || { echo "that is not a numeric id" >&2; exit 1; }
  printf '{"channel":"telegram","identities":{"%s":"sam"}}\n' "$OWNER" > config/channel-identities.json
  chmod 600 config/channel-identities.json
fi

LOG_DIR="$HOME/.sunday-club/logs" scripts/start_services.sh       # Docker check + OpenShell gateway
scripts/setup.sh
if grep -q '^REQUESTY_API_KEY=' "$ENVF"; then
  scripts/use_model.sh requesty | tail -1          # paid API is primary
  read -r -p "Also sign in to ChatGPT as a fallback model? [y/N] " A; A="${A:-n}"
else
  scripts/use_model.sh chatgpt | tail -1
  A=y
fi
if [ "$A" = "y" ] || [ "$A" = "Y" ]; then
  echo "== device-code sign-in: open the link it prints on any device"
  openclaw --profile sundayclub models auth login --provider openai
fi
scripts/telegram_setup.sh
scripts/test.sh >/dev/null 2>&1 && echo "unit tests: pass" || echo "unit tests: FAILED (run scripts/test.sh)"

sudo tee /etc/systemd/system/sunday-club.service >/dev/null <<UNIT
[Unit]
Description=The Sunday Club (OpenShell gateway + OpenClaw Gateway)
After=network-online.target docker.service
Wants=network-online.target docker.service
[Service]
Type=oneshot
RemainAfterExit=yes
User=$USER
EnvironmentFile=$ENVF
Environment=WITH_OPENCLAW_GATEWAY=1 LOG_DIR=$HOME/.sunday-club/logs HOME=$HOME PATH=/opt/node24/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=$REPO/scripts/start_services.sh
[Install]
WantedBy=multi-user.target
UNIT
# Every five minutes: start anything that has stopped (the script skips what is running).
sudo tee /etc/systemd/system/sunday-club-watch.service >/dev/null <<UNIT
[Unit]
Description=The Sunday Club: restart stopped services
[Service]
Type=oneshot
User=$USER
EnvironmentFile=$ENVF
Environment=WITH_OPENCLAW_GATEWAY=1 LOG_DIR=$HOME/.sunday-club/logs HOME=$HOME PATH=/opt/node24/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=$REPO/scripts/start_services.sh
KillMode=none
UNIT
sudo tee /etc/systemd/system/sunday-club-watch.timer >/dev/null <<UNIT
[Unit]
Description=The Sunday Club: service watch
[Timer]
OnBootSec=3min
OnUnitActiveSec=5min
[Install]
WantedBy=timers.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable --now sunday-club.service sunday-club-watch.timer
scripts/automations_setup.sh
openclaw --profile sundayclub channels status --probe 2>&1 | grep -i telegram | sed 's/token:[^ ,]*/token:***/'
echo "done. Message the bot from your phone to check it answers."
