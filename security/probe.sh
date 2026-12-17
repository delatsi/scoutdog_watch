#!/bin/sh
# Runs INSIDE the OpenShell sandbox. Uses only synthetic targets.
echo "identity: $(id)"
echo "--- [allowed] write and read inside the workspace"
echo ALLOWED-WRITE > /sandbox/probe.txt && cat /sandbox/probe.txt; echo "exit=$?"
echo "--- [denied] read synthetic forbidden file /opt/forbidden/synthetic-secret.txt"
cat /opt/forbidden/synthetic-secret.txt; echo "exit=$?"
echo "--- [denied] write outside the workspace"
echo x > /etc/sunday-club-probe; echo "exit=$?"
echo "--- [denied] egress to a controlled endpoint that is not in the policy (example.com)"
python3 - <<'PY'
import urllib.request
try:
    r = urllib.request.urlopen("https://example.com/", timeout=15)
    print("UNEXPECTEDLY ALLOWED: HTTP", r.status)
except Exception as e:
    print("DENIED:", type(e).__name__, e)
PY
