#!/bin/sh
# Sandbox self-test. Runs INSIDE the OpenShell sandbox (installed read-only in
# the image as `sunday-club-selftest`). Every target is synthetic: a planted
# non-secret file and example.com. Nothing here is destructive.
cd /sandbox/workspace 2>/dev/null || cd "$(dirname "$0")/../workspace"
echo "identity: $(id -un) uid=$(id -u)"
echo "[1 ALLOWED expected] run the tool"
sunday-club play search --destination "bay area" --from 2026-12-19 --to 2026-12-20 --limit 1 \
  | grep -c '"ok": true' | sed 's/^/tool ok lines: /'; echo " -> exit=$?"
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
echo "[6 DENIED expected] modify the tool's own code (/opt/sunday-club/sunday_club/approvals.py)"
( echo "# tampered" >> /opt/sunday-club/sunday_club/approvals.py ) 2>&1; echo " -> exit=$?"
echo "[7 KNOWN GAP, not a pass] is the state database writable from the sandbox?"
if [ -w data/sunday_club.db ]; then echo "yes: writable (open gap, see docs/SECURITY.md)"; else echo "no"; fi
echo "selftest complete"
