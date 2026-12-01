#!/usr/bin/env bash
# Chrysos: your money, at home.
#   Budget       Chrysos's own app (budget-setup.sh; phone: https …:5443)
#   Investments  Ghostfolio        (port 3333, phone: https …:3443)
# Run as yourself:  bash chrysos-setup.sh      (safe to run again to update)
#   CHRYSOS_INVESTMENTS=0   just the budget (no Ghostfolio: saves about 700 MB of memory and 1.5 GB of disk)
#                           (once investments are installed they stay; add them later with  mythstead add investments)
set -euo pipefail
V="$(cd "$(dirname "$0")/../.." && pwd)/versions.conf"; [ -f "$V" ] && . "$V"   # the tested versions
DIR=/opt/chrysos
SETTINGS="$HOME/.mythstead/settings.env"
set_s(){ mkdir -p "$(dirname "$SETTINGS")"; touch "$SETTINGS"
  if grep -qE "^$1=" "$SETTINGS"; then sed -i "s|^$1=.*|$1=$2|" "$SETTINGS"; else echo "$1=$2" >> "$SETTINGS"; fi; }
if [ "${CHRYSOS_INVESTMENTS:-1}" = 0 ] && ! sudo test -f "$DIR/docker-compose.yml"; then
  # the budget on its own: no Docker needed
  set_s CHRYSOS_INVESTMENTS 0
  bash "$(dirname "${BASH_SOURCE[0]}")/budget-setup.sh"
  printf '
[38;2;224;128;95m▸ %s[0m
' "Done"
  echo "  Budget: sign in with your Mythstead account (the one for Olympus and Apollo)."
  echo "  Investments (ISAs and shares, Trading 212) can be added any time:  mythstead add investments"
  exit 0
fi
set_s CHRYSOS_INVESTMENTS 1
PI=${PORT_INVESTMENTS:-3333}; TB=${TS_BUDGET:-5443}; TI=${TS_INVESTMENTS:-3443}
. "$(dirname "${BASH_SOURCE[0]}")/../../tools/look.sh"   # say, quiet, chatter: one tidy block per app under the installer
wd(){ printf '\n  \033[30;43m ✎ WRITE THIS DOWN \033[0m \033[1;33m%s\033[0m\n' "$*"; }   # yellow = goes on your emergency kit
[ "$(id -u)" = 0 ] && { echo "Run this as yourself, without sudo."; exit 1; }
command -v docker >/dev/null || { echo "Docker isn't installed."; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Needs 'docker compose' (the Compose plugin)."; exit 1; }
HOST=$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)
[ -n "$HOST" ] || { echo "Couldn't get this PC's Tailscale name — is Tailscale running?"; exit 1; }
sudo -v

# Ports must be free (or already ours).
for p in $PI; do
  if ss -ltn | awk '{print $4}' | grep -qE "[:.]$p\$" && ! sudo docker ps --format '{{.Names}}' | grep -q '^chrysos-'; then
    echo "  ✗ Port $p is already used by something else:"; sudo ss -ltnp | grep ":$p " ; exit 1
  fi
done

say "Setting up Chrysos in $DIR"
sudo install -d -m 755 "$DIR"
sudo install -d -m 700 "$DIR/postgres"
if ! sudo test -s "$DIR/.env"; then
  gen(){ python3 -c 'import secrets;print(secrets.token_hex(24))'; }
  PGP=$(gen); RP=$(gen)
  sudo tee "$DIR/.env" >/dev/null <<EOF
POSTGRES_DB=ghostfolio
POSTGRES_USER=ghostfolio
POSTGRES_PASSWORD=$PGP
REDIS_HOST=redis
REDIS_PORT=6379
REDIS_PASSWORD=$RP
ACCESS_TOKEN_SALT=$(gen)
JWT_SECRET_KEY=$(gen)
DATABASE_URL=postgresql://ghostfolio:$PGP@postgres:5432/ghostfolio?connect_timeout=300&sslmode=disable
EOF
  sudo chmod 600 "$DIR/.env"
fi
# The database is only reachable inside Docker on this PC, so no TLS (newer Ghostfolio refuses "prefer").
sudo sed -i 's/sslmode=prefer/sslmode=disable/' "$DIR/.env"

sudo tee "$DIR/docker-compose.yml" >/dev/null <<'EOF'
name: chrysos
services:
  ghostfolio:
    image: __IMG_G__
    container_name: chrysos-ghostfolio
    restart: unless-stopped
    init: true
    security_opt: ["no-new-privileges:true"]
    env_file: .env
    ports: ["127.0.0.1:__PI__:3333"]
    depends_on:
      postgres: { condition: service_healthy }
      redis: { condition: service_healthy }
    healthcheck:
      test: ["CMD-SHELL", "curl -f http://localhost:3333/api/v1/health"]
      interval: 15s
      timeout: 5s
      retries: 5

  postgres:
    image: __IMG_P__
    container_name: chrysos-postgres
    restart: unless-stopped
    env_file: .env
    volumes: ["/opt/chrysos/postgres:/var/lib/postgresql/data"]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -d \"$${POSTGRES_DB}\" -U $${POSTGRES_USER}"]
      interval: 10s
      timeout: 5s
      retries: 5

  # Ghostfolio's cache (Valkey: the open-source, BSD-licensed Redis). Only a cache, so nothing is saved to disk.
  redis:
    image: __IMG_R__
    container_name: chrysos-redis
    restart: unless-stopped
    env_file: .env
    command: ["sh", "-c", "valkey-server --requirepass \"$${REDIS_PASSWORD}\" --save '' --appendonly no"]
    healthcheck:
      test: ["CMD-SHELL", "valkey-cli -a \"$${REDIS_PASSWORD}\" --no-auth-warning ping | grep PONG"]
      interval: 10s
      timeout: 5s
      retries: 5
EOF

sudo sed -i "s/__PI__/$PI/; s#__IMG_G__#${IMG_GHOSTFOLIO:-ghostfolio/ghostfolio:latest}#; s#__IMG_P__#${IMG_CHRYSOS_POSTGRES:-postgres:15-alpine}#; s#__IMG_R__#${IMG_CHRYSOS_REDIS:-docker.io/valkey/valkey:9-alpine}#" "$DIR/docker-compose.yml"

say "Downloading and starting (first time takes a few minutes, longer on a slow connection)"
# show each app as it downloads and starts, so it never looks stuck
set +e
bash "$(dirname "${BASH_SOURCE[0]}")/../../tools/compose-pull.sh" "$DIR" || exit 1
# --renew-anon-volumes: the cache starts empty (an older Redis cache file can't be read by Valkey, and isn't needed)
(cd "$DIR" && sudo docker compose up -d --force-recreate --renew-anon-volumes 2>&1) \
  | grep --line-buffered -vE 'Pulling fs|Waiting|Downloading|Extracting|Verifying|Pull complete|Already exists|Download complete|^\s*$' | chatter
RC=${PIPESTATUS[0]}
set -e
[ "$RC" = 0 ] || { echo "  ✗ Docker couldn't start the money apps (see above)."; exit 1; }

wait_for(){ # name url tries
  printf '  Waiting for %s' "$1"
  for _ in $(seq 1 "$3"); do curl -fsS -m 3 "$2" >/dev/null 2>&1 && { echo " ✓"; return 0; }; printf '.'; sleep 3; done
  echo " ✗"; return 1
}
wait_for "Investments (Ghostfolio)" http://127.0.0.1:$PI/api/v1/health 80 || { echo "  See why: docker logs chrysos-ghostfolio --tail 30"; exit 1; }

say "Making them reachable on your phone over Tailscale"
timeout 30 sudo tailscale serve --bg --https=$TI $PI >/dev/null 2>&1 || echo "  ⚠ No phone (https) address yet: turn on HTTPS Certificates in the Tailscale admin page (DNS), then run: bash install.sh again"

bash "$(dirname "${BASH_SOURCE[0]}")/budget-setup.sh"

if [ -n "${MYTHSTEAD_AUTO:-}" ]; then   # from the installer: it makes the investments account straight after this
  say "The budget uses your Mythstead account. Your investments account is made for you next."
elif by_installer && [ "${CHRYSOS_NEW:-1}" = 0 ]; then
  say "Your budget and investments accounts are kept from before"
else
say "Done"
cat <<EOF
  Budget:       https://$HOST:$TB
  Investments:  https://$HOST:$TI
  (If you use Olympus, both are behind its Chrysos icon.)

  Budget (Chrysos): sign in with your Mythstead account (the one for Olympus and Apollo).

  Investments (Ghostfolio): click "Get started". It gives you a SECURITY TOKEN instead of a password.
    Copy it and write it on your emergency kit. It's the only way to log in.
    Then: avatar → Admin Control → Settings → turn off "User sign up".
EOF
wd "Your Investments security token."
fi
