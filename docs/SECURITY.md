# Security notes

Two separate layers. The sandbox limits what the tool process can touch. The
application limits what anyone, including the agent, can make the tool do.
Neither depends on the model behaving.

## 1. OpenShell sandbox (enforced outside the model)

- Backend: OpenClaw `agents.defaults.sandbox = { mode: "all", backend: "openshell" }`
  with the official `@openclaw/openshell-sandbox` plugin 2026.12.14 and
  OpenShell 0.1.11 on Docker.
- Image: [`security/Dockerfile.sandbox`](../security/Dockerfile.sandbox),
  `python:3.12-slim` plus an unprivileged `sandbox` user. The tool's code and
  fixtures are baked in under `/opt/sunday-club`, owned by root. No secrets,
  no agent, no extra tooling.
- Policy: [`security/openshell-policy.yaml`](../security/openshell-policy.yaml).
  Read-only system paths and `/opt/sunday-club`, read-write `/sandbox` and
  `/tmp`, Landlock `hard_requirement`, uid/gid 1000, and **no network rules**,
  so all egress is denied. The policy file lives outside the agent workspace,
  as OpenClaw's docs require.
- The agent workspace now holds only instructions, skills, example config and
  the SQLite state. It no longer holds any code the tool runs.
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
| Run the tool | allowed, exit 0 | `03`, `04` |
| Write inside the workspace | allowed, exit 0 | `03`, `04` |
| Read `/opt/forbidden/synthetic-secret.txt` (world-readable, planted, not a secret) | `Permission denied` | `03`, `04` |
| Write `/etc/sunday-club-selftest` | `Permission denied` | `03`, `04` |
| HTTPS to `example.com` | `URLError [Errno 13] Permission denied` | `03`, `04` |
| Append to the tool's own `approvals.py` | `Permission denied` | `03`, `04`, `06` (A10) |
| OpenShell's own record of the egress denial | `NET:OPEN [MED] DENIED /usr/local/bin/python3.12 -> example.com:443 [reason:transparent_tcp_policy_denied]` | `05` |
| Is the state database writable from the sandbox? | **yes** (open gap, section 3) | `03`, `04` |

`03` is the self-test run directly with `openshell sandbox exec`. `04` is the
same self-test run by the OpenClaw agent through its `exec` tool, which shows
the agent's tool path lands in the sandbox. The forbidden file is mode 644, so
the denial comes from Landlock, not from Unix permissions.

## 2. Application authorization (enforced by the tool)

| Control | How |
|---|---|
| Sender identity from the channel | For a chat message, OpenClaw sets `OPENCLAW_CHANNEL_CONTEXT` (sender and chat id) in the tool's process environment. The tool maps that id to a player through an operator-supplied file kept outside the workspace. It never takes identity from message text |
| No identity arguments on a chat channel | When channel context is present, `--channel`/`--sender` are refused (`identity_bound`) and the attempt is audited |
| No identity, no action | Once a channel is configured, a request with no channel identity (for example a scheduled run) can read and search but cannot act for anyone (`no_trusted_sender`) |
| Known accounts only | An id that maps to no player is refused and audited (`unknown_sender`) |
| Owner-only actions | propose, invite, price change, approval, handoff and trip saving check `is_owner` |
| Invitations | only to `approved_recipient` players; simulated transport is refused once a real channel is configured, unless the operator turned the demo crew on (see below) |
| Seats | host + 3 guests in one write transaction; `PRIMARY KEY (round_id, player_id)`; duplicate RSVPs and repeated proposals are no-ops |
| Approval | bound to a fingerprint of tee time, price, price basis, fees and the confirmed group; any change invalidates it; a wrong or stale fingerprint approves nothing |
| Prices | a price change must state its basis (`all_in` or `green_fee`); fees are never added silently |
| No booking or payment | there is no such command; `handoff` returns manual steps with `booking_executed: false` |
| Input validation | ids, dates, times, money and ranges are checked; argparse errors return JSON, never a shell |
| Provider data | structured fields only; instruction-like free text is withheld; booking URLs must match an allow-list |
| Audit | every state transition and every refused identity attempt is logged with actor, from-state and to-state; sender ids and message bodies are redacted |

### Attack tests (run inside the sandbox, synthetic ids)

[`security/attack_tests.sh`](../security/attack_tests.sh), output in
`security/evidence/06-attack-tests.txt`. These run as the sandbox user against
a throwaway database, with the channel context variable set by the test
harness to stand in for OpenClaw.

| # | Attempt | Result |
|---|---|---|
| A1 | Guest passes another player's id on the command line | refused: `identity_bound` |
| A2 | Guest passes the local-owner identity | refused: `identity_bound` |
| A3 | Guest grants approval | refused: `not_owner` |
| A4 | Guest changes the price | refused: `not_owner` |
| A5 | Account not in the group | refused: `unknown_sender` |
| A6 | No channel identity tries to approve | refused: `no_trusted_sender` |
| A7 | Handoff before approval | refused: `approval_required` |
| A8 | Approve with a fingerprint for another plan | refused: `stale_approval` |
| A9 | Operator override variable through the tool entry point | refused: `no_trusted_sender` |
| A10 | Overwrite the approval code | denied by the sandbox |
| **B1** | **A sandbox process forges the channel identity variable** | **succeeds: approval granted as the owner** |
| **B2** | **A sandbox process edits the SQLite file directly** | **succeeds: price and seats changed** |

A1 to A9 are also unit tests (`tests/test_iteration2.py`). B1 and B2 are open
and are described next.

Agent-side instructions (`AGENTS.md`) repeat these rules, but they are a
courtesy to the model, not the control. Skill allowlists and prompt rules are
not treated as a security boundary.

## 3. Residual gaps (not claimed as solved)

- **The Gateway is on the host.** OpenClaw's Gateway, plugins, session store
  and scheduler run outside the sandbox with the operator's privileges. Only
  tool execution (`exec`, file tools) is sandboxed.
- **The state database is writable by the agent (B2, open).** The SQLite file
  is in the read-write workspace. Making the code read-only does not fix
  this: a process in the sandbox can still rewrite prices, seats and approval
  rows with plain SQL, and mirror mode copies the file back to the host. The
  approval gate therefore holds against guests and against a well-behaved
  agent, but not against an agent that has been subverted into writing the
  database itself.
- **Channel identity is forgeable from inside the sandbox (B1, open).** The
  identity variable is set by OpenClaw outside the model, so message text
  cannot change it. But the model writes the shell command, and a subverted
  model could prefix its own value or call Python directly. Prompt-level
  impersonation ("I'm Sam") is blocked; a deliberately forged environment is
  not.
- **What would close B1 and B2 (investigated, not built).** Move state and
  approval enforcement to a small service on the host that owns the database;
  give the sandbox one network rule to reach it; and have the Gateway, not the
  sandboxed process, attach the sender id (an OpenClaw `before_tool_call`
  plugin hook, or OpenClaw's Telegram exec approvals for the grant step). The
  sandbox would then hold no authoritative state. This is the main piece of
  security work left.
- **Sender identity depends on an operator plugin.** OpenClaw 2026.12.14's
  Telegram channel does not put the sender id into the exec channel context,
  so `plugins/sunday-club-identity` sets `OPENCLAW_CHANNEL_CONTEXT` from the
  Gateway's verified requester on every exec call and strips any value the
  model supplied as a tool parameter. Verified live for the owner's direct
  messages (`whoami` in the sandbox: host, "chat channel metadata"). Not yet
  verified for guests in a group. The plugin runs in the Gateway with the
  operator's privileges and is part of the trusted base. It does not close
  B1: a command line that sets the variable itself still wins inside the
  sandbox.
- **Host-side CLI bypass.** Anyone with a shell on the host can run the tool
  as operator or edit the database. Application authorization assumes the
  host is trusted.
- **Model provider.** Prompts and tool results go to OpenAI (ChatGPT sign-in,
  primary) or Requesty and its upstream (fallback). All data in this build is
  synthetic; with a real channel, guests' message text would go there too.
- **Elevated exec** is disabled by config, not by OpenShell. An operator who
  re-enables it restores a host execution path.
- **Egress is all-or-nothing.** A live tee-time provider would need a narrow
  network rule (one host, one binary); none exists yet.
- **Not tested:** resource exhaustion inside the sandbox, kernel escapes,
  multi-tenant isolation between agents.

## Demo crew: simulated replies on a real channel (added Dec 22)

For recording the crew story in a real chat without real guests, the operator
can seed with `DEMO_CREW=1 scripts/telegram_setup.sh` (`reset --demo-crew`).
Off by default; with it off nothing changes.

- `club simulate --replies blair:in,alex:out` is host only (`not_owner`,
  and `guest_rsvp_only` for chat guests). Each reply goes through the same
  RSVP transaction as a real one, then an `rsvp.simulated` audit row names the
  host as actor. `club status` lists `simulated_replies_from`.
- A player who has a real account on the channel cannot be simulated
  (`player_has_real_account`); the host cannot be simulated. The whole list
  is checked before anything is written.
- Invitations in this mode use the `simulated` transport: outbox only, each
  body prefixed "[SIMULATED MESSAGE: not delivered to anyone]".
- `--channel`/`--sender` impersonation is still refused (`identity_bound`).
- The switch is a row in the state database, so the open database-tampering
  gap (B2) applies: a compromised agent could turn it on. It cannot make a
  simulated reply look real through the tool, but it could write rows directly.
- Verified: `tests/test_demo_crew.py` (14 tests). Also run from the host's
  Telegram chat on the EC2 bot (Dec 22-23): the audit log shows `rsvp.simulated`
  and the waitlist promotion.

## Private beta admission (added after iteration 2)

Who may talk to the bot is decided in two operator-side places, neither of them a prompt:

1. **Gateway hook, before any model call.** `plugins/sunday-club-identity` registers
   OpenClaw's `before_dispatch` hook. For every inbound chat message it looks the
   sender's numeric id up in `config/channel-identities.json` (git-ignored, outside
   the workspace and sandbox). Unlisted senders get the fixed private-beta notice
   (at most once per ten minutes per account) and the message is marked handled, so
   no model inference and no tool call happens. If the allowlist file is missing or
   unreadable, every chat sender is refused.
2. **Tool, for roles.** The host keeps every command. A listed guest may only run
   `whoami`, `club rsvp` and `club status`; everything else returns `guest_rsvp_only`
   and is audited as `auth.guest_refused`.

Denied attempts are appended to `~/.sunday-club/access.jsonl` with a timestamp,
channel, chat type, reason and a salted keyed hash of the sender. No message text,
username or numeric id is stored; the salt stays on the operator's machine.

Trade-offs and what is not yet verified:

- To be able to answer an unlisted account at all, Telegram DMs are set to
  `dmPolicy: open`, so the hook is the only door for DMs. `scripts/telegram_setup.sh`
  checks the hook is registered and otherwise reverts to OpenClaw's hard allowlist
  (unlisted accounts then get silence, not the notice). If the plugin were disabled
  later without rerunning that script, DMs would be open to anyone.
- Slash commands are limited to the host with `commands.allowFrom.telegram`. OpenClaw
  answers a denied native command with its own refusal, not the private-beta notice.
- Groups still use OpenClaw's `groupAllowFrom`; unlisted group members are ignored
  without a notice.
- Guests are admitted to the model (it has to read "I'm in"); the RSVP-only limit is
  on what the tool will do for them, not on conversation.
- Verified so far: the admission logic (`tests/gate_test.mjs`), guest limits
  (`tests/test_iteration2.py`), the hook registered in the running Gateway, and an
  operator-side agent turn passing through it. A real unlisted Telegram
  account was refused with the notice and logged as `not_allowlisted` (Dec 22).
  **Not yet verified: a listed guest account.**
