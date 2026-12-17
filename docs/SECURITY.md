# Security notes

Two separate layers. The sandbox limits what the tool process can touch. The
application limits what anyone, including the agent, can make the tool do.
Neither depends on the model behaving.

## 1. OpenShell sandbox (enforced outside the model)

- Backend: OpenClaw `agents.defaults.sandbox = { mode: "all", backend: "openshell" }`
  with the official `@openclaw/openshell-sandbox` plugin 2026.12.14 and
  OpenShell 0.1.11 on Docker.
- Image: [`security/Dockerfile.sandbox`](../security/Dockerfile.sandbox),
  `python:3.12-slim` plus an unprivileged `sandbox` user. No secrets, no agent,
  no extra tooling.
- Policy: [`security/openshell-policy.yaml`](../security/openshell-policy.yaml).
  Read-only system paths, read-write `/sandbox` and `/tmp`, Landlock
  `hard_requirement`, uid/gid 1000, and **no network rules**, so all egress is
  denied. The policy file lives outside the agent workspace, as OpenClaw's
  docs require.
- OpenClaw tool policy for sandboxed sessions is cut down to
  `exec, process, read, ls, session_status`; `tools.elevated.enabled = false`
  removes the "run exec on the host" escape hatch.
- Host secrets: the model API key never enters the sandbox or the workspace.
  The sandbox has no providers attached (`autoProviders: false`).

### Evidence (genuine output, synthetic targets)

Captured by [`security/run_evidence.sh`](../security/run_evidence.sh) into
[`security/evidence/`](../security/evidence/):

| Test | Result | Where |
|---|---|---|
| Run the tool in the workspace | allowed, exit 0 | `03`, `04` |
| Write inside the workspace | allowed, exit 0 | `03`, `04` |
| Read `/opt/forbidden/synthetic-secret.txt` (world-readable, planted, not a secret) | `Permission denied` | `03`, `04` |
| Write `/etc/sunday-club-selftest` | `Permission denied` | `03`, `04` |
| HTTPS to `example.com` | `URLError [Errno 13] Permission denied` | `03`, `04` |
| OpenShell's own record of the egress denial | `NET:OPEN [MED] DENIED /usr/local/bin/python3.12 -> example.com:443 [reason:transparent_tcp_policy_denied]` | `05` |

`03` is the self-test run directly with `openshell sandbox exec`. `04` is the
same self-test run by the OpenClaw agent through its `exec` tool, which shows
the agent's tool path lands in the sandbox. The forbidden file is mode 644, so
the denial comes from Landlock, not from Unix permissions.

## 2. Application authorization (enforced by the tool)

| Control | How |
|---|---|
| Known identities only | `(channel, sender)` must map to a player; unknown senders are rejected and audited |
| Owner-only actions | propose, invite, price change, approval, handoff all check `is_owner` |
| Invitations | only to `approved_recipient` players; simulated transport is labelled in the message itself |
| Seats | host + 3 guests in one write transaction; `PRIMARY KEY (round_id, player_id)`; duplicates are no-ops |
| Approval | bound to a fingerprint of tee time, price, fees and the confirmed group; any change invalidates it; a wrong or stale fingerprint approves nothing |
| No booking or payment | there is no such command; `handoff` returns manual steps with `booking_executed: false` |
| Input validation | ids, dates, times, money and ranges are checked; argparse errors return JSON, never a shell |
| Provider data | structured fields only; instruction-like free text is withheld; booking URLs must match an allow-list |
| Audit | every state transition is logged with actor, from-state and to-state; sender ids and message bodies are redacted |

Agent-side instructions (`AGENTS.md`) repeat these rules, but they are a
courtesy to the model, not the control. Skill allowlists and prompt rules are
not treated as a security boundary.

## 3. Residual gaps (not claimed as solved)

- **The Gateway is on the host.** OpenClaw's Gateway, plugins, session store
  and scheduler run outside the sandbox with the operator's privileges. Only
  tool execution (`exec`, file tools) is sandboxed.
- **Mirror sync is a trust path.** The sandbox can write anything under the
  workspace, and mirror mode copies it back to the host, including the Python
  source of the tool and the SQLite file. A compromised sandbox process could
  alter state or code that later runs in the sandbox again. It cannot escape
  the workspace directory on the host (OpenClaw pins the root and rejects
  symlinks), and `.git` is excluded from sync. For a real deployment the code
  should be baked into the image read-only with only `data/` writable; that
  was not done here.
- **Host-side CLI bypass.** Anyone with a shell on the host can run the tool
  or edit the database directly. The demo's simulated guest replies use
  exactly that path. Application authorization assumes the transport that
  supplies `--channel/--sender` is honest.
- **Identity on the local interface.** The local operator is treated as the
  owner. With a real chat channel, sender ids must be taken from transport
  metadata; that mapping was not tested against a live channel.
- **Model provider.** Prompts and tool results go to Requesty and its
  upstream. The free-tier models' terms say prompts may be retained and used
  for training. All data in this build is synthetic.
- **Elevated exec** is disabled by config, not by OpenShell. An operator who
  re-enables it restores a host execution path.
- **Egress is all-or-nothing.** A live tee-time provider would need a narrow
  network rule (one host, one binary); none exists yet.
- **Not tested:** resource exhaustion inside the sandbox, kernel escapes,
  multi-tenant isolation between agents.
