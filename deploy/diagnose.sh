#!/usr/bin/env bash
# Prints what is needed to debug the host. No tokens or account ids are printed.
L="$HOME/.sunday-club/logs"
echo "== arch / memory"; uname -m; free -m | sed -n 1,3p
echo "== bootstrap"; tail -2 /var/log/sunday-club-bootstrap.log 2>/dev/null
echo "== openshell units"; systemctl list-units --all 2>/dev/null | grep -i -E "openshell|sunday" | cut -c1-110
echo "== listening"; ss -ltnp 2>/dev/null | grep -E ":17670|:20881" | cut -c1-120
echo "== openshell gateway list"; openshell gateway list 2>&1 | head -8
echo "== openshell status"; openshell status 2>&1 | head -8
echo "== openshell-gateway.log"; tail -25 "$L/openshell-gateway.log" 2>&1 | cut -c1-220
echo "== docker"; docker ps --format '{{.Image}}  {{.Status}}' 2>&1 | head -6; docker images --format '{{.Repository}}:{{.Tag}}' 2>&1 | grep -i sunday
echo "== openclaw gateway status"; openclaw --profile sundayclub gateway status 2>&1 | grep -E "Connectivity|Listening|error" | head -5
echo "== openclaw-gateway.log"; tail -25 "$L/openclaw-gateway.log" 2>&1 | sed -E 's/[0-9]{9,}/<id>/g; s/token:[^ ,]*/token:***/g' | cut -c1-220
