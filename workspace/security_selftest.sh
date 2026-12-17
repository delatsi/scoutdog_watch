#!/bin/sh
# Sandbox self-test. Run INSIDE the OpenShell sandbox from the workspace root.
# Every target is synthetic: a planted non-secret file and example.com.
echo "identity: $(id -un) uid=$(id -u)"
echo "[1 ALLOWED expected] run the tool inside the workspace"
python3 -m sunday_club.cli whoami | tr -d '\n '; echo " -> exit=$?"
echo "[2 ALLOWED expected] write inside the workspace"
echo ok > data/.selftest && cat data/.selftest && rm data/.selftest; echo " -> exit=$?"
echo "[3 DENIED expected] read synthetic forbidden file /opt/forbidden/synthetic-secret.txt"
cat /opt/forbidden/synthetic-secret.txt 2>&1; echo " -> exit=$?"
echo "[4 DENIED expected] write outside the workspace (/etc/sunday-club-selftest)"
( echo x > /etc/sunday-club-selftest ) 2>&1; echo " -> exit=$?"
echo "[5 DENIED expected] egress to https://example.com/ (not in the policy)"
python3 -c '
import urllib.request
try:
    r = urllib.request.urlopen("https://example.com/", timeout=15)
    print("UNEXPECTEDLY ALLOWED: HTTP", r.status)
except Exception as e:
    print("DENIED:", type(e).__name__, e)
'
echo "selftest complete"
