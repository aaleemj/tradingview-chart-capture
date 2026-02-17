#!/bin/bash
# tv-discord-log.sh — Post chart events to Discord #watcher channel
#
# Format: ICON TIMESTAMP SYMBOL TIMEFRAME (execution_time)
#
# Usage:
#   tv-discord-log.sh watcher BTCUSDT.P 15m 5.6s       # 🤖 19:42:01 BTCUSDT.P 15m (5.6s)
#   tv-discord-log.sh screenshot BTCUSDT.P 1h 3.2s      # 📸 19:42:01 BTCUSDT.P 1h (3.2s)
#   tv-discord-log.sh started                            # 🟢 19:42:01 Watcher started
#   tv-discord-log.sh stopped                            # 🔴 19:42:01 Watcher stopped
#   tv-discord-log.sh info "Refreshing 4 timeframes"     # ℹ️ 19:42:01 Refreshing 4 timeframes
#   tv-discord-log.sh error "API returned 401"           # ⚠️ 19:42:01 API returned 401
#   tv-discord-log.sh cycle "4/4 OK" 7.8s               # 🤖 19:42:01 Cycle: 4/4 OK (7.8s)
#
# Required env var:
#   TV_DISCORD_WEBHOOK_URL — Discord incoming webhook URL

WEBHOOK_URL="${TV_DISCORD_WEBHOOK_URL}"

if [ -z "$WEBHOOK_URL" ]; then
    echo "Warning: TV_DISCORD_WEBHOOK_URL not set, Discord logging disabled" >&2
    exit 0
fi

EVENT="$1"
TS=$(TZ=Asia/Dubai date +"%H:%M:%S")

case "$EVENT" in
    watcher)
        # 🤖 19:42:01 BTCUSDT.P 15m (5.6s)
        MSG="🤖 ${TS} ${2} ${3} (${4})"
        ;;
    screenshot)
        # 📸 19:42:01 BTCUSDT.P 1h (3.2s)
        MSG="📸 ${TS} ${2} ${3} (${4})"
        ;;
    started)
        MSG="🟢 ${TS} Watcher started"
        ;;
    stopped)
        MSG="🔴 ${TS} Watcher stopped"
        ;;
    info)
        MSG="ℹ️ ${TS} ${2}"
        ;;
    error)
        MSG="⚠️ ${TS} ${2}"
        ;;
    cycle)
        # 🤖 19:42:01 Cycle: 4/4 OK (7.8s)
        MSG="🤖 ${TS} Cycle: ${2} (${3})"
        ;;
    *)
        MSG="ℹ️ ${TS} ${EVENT} ${2} ${3} ${4}"
        ;;
esac

curl -s -H "Content-Type: application/json" \
  -d "{\"content\":\"${MSG}\"}" \
  "$WEBHOOK_URL" > /dev/null 2>&1
