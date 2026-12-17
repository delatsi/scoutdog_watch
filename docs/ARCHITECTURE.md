# Architecture

```
 owner (local OpenClaw interface, or a chat channel)
        |
        v
 +---------------------------- host ------------------------------+
 |  OpenClaw Gateway / agent runtime  (profile: sundayclub)        |
 |    - model: Requesty (free-tier Nemotron 3 Ultra, Gemma fallback)|
 |    - workspace/AGENTS.md, SOUL.md, USER.md, skills/*/SKILL.md    |
 |    - session context, scheduler (automations)                   |
 |    - tool policy: exec/read/ls only, elevated exec disabled     |
 |        |  exec tool call                                        |
 |        v                                                        |
 |  OpenShell plugin  -- openshell CLI -->  OpenShell gateway      |
 |        |  (mirror sync workspace in, run over SSH, sync back)   |
 +--------|--------------------------------------------------------+
          v
 +------------------- OpenShell sandbox (Docker) -------------------+
 |  image sunday-club-sandbox:0.1, uid 1000, Landlock hard          |
 |  /sandbox/workspace  rw   (the mirrored agent workspace)         |
 |  /usr /bin /lib /etc ro   everything else: denied                |
 |  network: no rules, every outbound connection denied             |
 |                                                                  |
 |  python3 -m sunday_club.cli <command>  --> one JSON object       |
 |     providers/ (fixture)  ranking  rsvp  approvals  trip         |
 |     train  style  brief   db (SQLite: data/sunday_club.db)       |
 +------------------------------------------------------------------+
```

## Who decides what

| Concern | Decided by |
|---|---|
| Understanding the request, choosing a skill, writing the reply | the model, inside OpenClaw |
| Which tee times are feasible and how they rank | `ranking.py`, integer scoring with reasons |
| Who gets a seat, waitlist order, promotion | `rsvp.py`, one `BEGIN IMMEDIATE` SQLite transaction per change |
| All money | integer cents in Python; the model quotes `*_display` strings |
| Whether a plan is approved | `approvals.py`: fingerprint of round + price + confirmed group |
| What the tool process can touch | OpenShell policy, enforced outside the model |

The model is used for interpretation and narrative only. If it misreads a
request, the worst case is a wrong question to the tool; it cannot overbook a
round, change a price in its head, or approve on the owner's behalf, because
the tool rejects those.

## The tool

`workspace/sunday_club` is stdlib-only Python (3.11+). The CLI prints exactly
one JSON object per call: `{"ok": true, ...}` or
`{"ok": false, "error": {"code", "message"}}` with exit status 2.

- **Provider interface** (`providers/base.py`): `search(destination, from, to)`
  and `get(id)`. Only `FixtureProvider` ships. Every record carries `source`,
  `observed_at`, `data_status`, `price_basis`, `fees_status` and an
  `availability` string that never asserts availability for fixtures.
  `booking_url` is passed through only if the source supplied an acceptable one.
- **Provider text is untrusted**: free text is length-limited and withheld if
  it looks like an instruction (`provider_text_withheld`). One fixture row
  carries a hostile note to prove it.
- **Identity**: every state-changing command resolves `(--channel, --sender)`
  to a known player. On the local interface the operator is the owner. Guests
  in the demo are synthetic identities on the `sim` channel.
- **Time and money**: `America/Los_Angeles` via `zoneinfo`; integer cents;
  `SUNDAY_CLUB_NOW` pins the clock for tests.

## State and persistence

SQLite at `workspace/data/sunday_club.db` (rollback journal, single file).
The OpenShell plugin runs in `mirror` mode: before each exec the host workspace
is synced into the sandbox, and synced back afterwards, so the host copy stays
the source of truth and state survives across turns, sessions, sandbox
recreation and scheduler runs. This was verified: a round created in one agent
turn is visible to later turns, to the scheduled briefing run, and to the host
CLI.

Conversation context (for example "go with your top-ranked option") is kept by
OpenClaw's session, not by the tool.

## Scheduling

Two recurring automations are defined with OpenClaw's scheduler
(`openclaw automations`): a Thursday 18:00 PT briefing and a Wednesday 09:00 PT
deal discovery, both `--session isolated`. No chat channel is configured in
this build, so delivery is off and results are read from the run history. A
one-shot briefing job was allowed to fire on its own schedule to verify a real
scheduled invocation; the recurring jobs themselves have not reached their
first scheduled time.

## Messaging channel

The demo uses OpenClaw's local interface (`openclaw agent`). Telegram was not
configured (no bot credentials), so invitations use the `simulated` transport
and say so. `club invite --transport agent_channel` returns message payloads
for the agent to deliver through a real channel, restricted to approved
recipients; that path is implemented but was not exercised against a real
channel.

## Running without systemd

The OpenShell Debian package ships a systemd user unit. In a container:

```bash
export OPENSHELL_LOCAL_TLS_DIR=$HOME/.local/state/openshell/tls
mkdir -p $HOME/.local/state/openshell/gateway
openshell-gateway generate-certs --output-dir $OPENSHELL_LOCAL_TLS_DIR \
  --server-san host.openshell.internal
STATE_DIRECTORY=$HOME/.local/state/openshell/gateway openshell-gateway &
openshell gateway add https://127.0.0.1:17670 --local --name openshell
openshell status
```

The gateway pulls `quay.io/ai-openshell/supervisor:0.1.11` on first start.
