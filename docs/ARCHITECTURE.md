# Architecture

```
 owner (local OpenClaw interface, or a chat channel)
        |
        v
 +---------------------------- host ------------------------------+
 |  OpenClaw Gateway / agent runtime  (profile: sundayclub)        |
 |    - model: ChatGPT sign-in (primary), Requesty paid fallback     |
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
 |  image sunday-club-sandbox:0.2, uid 1000, Landlock hard          |
 |  /sandbox/workspace  rw   (the mirrored agent workspace)         |
 |  /opt/sunday-club    ro   (tool code + fixtures, root-owned)     |
 |  /usr /bin /lib /etc ro   everything else: denied                |
 |  network: no rules, every outbound connection denied             |
 |                                                                  |
 |  sunday-club <command>                --> one JSON object       |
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

`sunday_club/` (baked read-only into the sandbox image at `/opt/sunday-club`) is stdlib-only Python (3.11+). The CLI prints exactly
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
one-shot briefing job fired on its own schedule on Dec 17, and the weekly
briefing fired on its real cron time (Thursday 6:00 pm PT) on Dec 18 with
status `ok` (`demo/evidence/weekly-brief-scheduled-run.json`). The weekly
deal-discovery job has not reached its first scheduled time. Delivery is "not
requested" until a chat channel is connected, so these runs reach no one yet.

## Messaging channel and identity

Without a channel, the demo uses OpenClaw's local interface: the operator is
the owner, invitations use the `simulated` transport, and guests are `sim`
identities. All of that is labelled.

Telegram is built on OpenClaw's own channel (`scripts/telegram_setup.sh`):
one allow-listed group, an allow-list of numeric account ids, and an
operator-side map from each id to one player. On a channel message OpenClaw
puts the sender id in `OPENCLAW_CHANNEL_CONTEXT` for the tool process; the
tool resolves the actor from that and refuses identity arguments. Invitations
then use `agent_channel`: the agent posts one invitation in the group. This
path is unit-tested and attack-tested with a stand-in context; it has not yet
run against a live bot.

## Shared context

Every command that takes `--round` defaults to the upcoming round
(`rsvp.current_round_id`). TRAIN, STYLE and BRIEF therefore describe the same
round with no arguments, and accept `--course`/`--date` to override. The
tool's clock can be pinned by the operator (`reset --demo-now`) so the dated
fixtures stay in the future; results then carry a `clock` label.

## Interrupted turns

OpenClaw fails over to the fallback model only when a turn's first model call
fails. If a later call fails, the turn ends and tool calls already made stay
committed. Writes are idempotent (RSVP, invite, propose), and
`sunday-club activity` lists what is saved; the agent is told to run it after
an interruption. Tested by killing the agent process after a committed
invite: the next turn reported the four saved invitations and sent none again.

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
