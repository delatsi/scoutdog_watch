# The Sunday Club — OpenClaw Challenge MVP

## Mission
Build a reproducible, working OpenClaw golf concierge in eight hours including submission preparation. Tagline: Play more. Plan less. One agent, six capabilities: PLAY (deals), CLUB (RSVP), TRAIN (practice), STYLE (wardrobe), AWAY (golf trips), BRIEF (digest). Prioritize a real end-to-end workflow over breadth. Do not merely use OpenClaw as a coding assistant: OpenClaw must run the agent, invoke tools, coordinate workflow and retain context.

## Operating instructions
Inspect the existing repository and installed tools first. Preserve existing work. Read current official documentation before choosing commands or config schemas; pin tested versions. Implement, test and document in vertical slices. Do not wait for approval for ordinary local coding; ask before paid services, external messages to real people, credentials changes, purchases, or publishing. Maintain BUILD_STATUS.md with completed tests, blockers, next task and demo commands. Never claim an integration is working without executing it. Use synthetic users and data in public artifacts; do not commit secrets or personal information. Keep scope tight; no frontend required.

## Architecture
Use Python 3.11+ (stdlib-first), SQLite, one OpenClaw agent workspace, native skills with SKILL.md YAML frontmatter, a small typed CLI returning JSON for deterministic operations, and one messaging channel (Telegram if credentials are available; OpenClaw local interface otherwise). OpenClaw schedules the discovery and digest jobs, invokes the CLI and interprets results. Keep OpenClaw Gateway separate from its OpenShell-managed tool execution sandbox. Use a supported persistent workspace mode and verify state survives agent turns. Do not assume skill allowlists are a security boundary. Use Requesty only if configured and supported by the installed release; otherwise use an available supported model.

References:
- https://docs.openclaw.ai/tools/skills
- https://docs.openclaw.ai/gateway/openshell
- https://github.com/NVIDIA/OpenShell
- https://dev.to/challenges/openclaw-2026-12-16

## Functional requirements
P0 PLAY: provider interface and deterministic fixture provider; optional authorized live source only if available. Accept date range, destination, per-player budget, desired time, distance/preferences and group size. Rank feasible options with transparent reasons. Include source, observed_at, fixture/live status, price basis, fees if known and booking URL if actually supplied. Never assert availability from fixtures. No scraping/access-control bypass or invented GolfNow API.
P0 CLUB: propose round, send invitations only to approved test recipients or simulate transport visibly; host occupies one of four slots by default, three guests accepted in transactional RSVP order, later guests waitlisted. Unique round/player constraint; duplicate RSVPs idempotent; authenticated sender identity; cancellation promotes next eligible guest and logs transition. Use atomic SQLite transactions and test concurrency. Approval tied to exact proposed round, price and group; changes invalidate approval. No real booking or payment in MVP. Provide manual booking handoff only.
P1 TRAIN: 30–45 minute practice plan from editable golfer profile, available equipment, focus areas and course demands. Distinguish recommendations from measured performance.
P1 STYLE: outfit from editable wardrobe inventory and sourced or labeled fixture weather; no purchases.
P1 AWAY: destination/date/round count/budget/tee-time windows/family blackout periods; use same provider and ranking; select non-overlapping rounds within total budget, include travel buffers as assumptions, flag missing data, return alternatives or honest infeasibility. Reuse CLUB for optional group trip invitations; do not implement hotel, rental, air or loyalty booking.
P1 BRIEF: consolidate round, RSVP state, approval status, weather, practice, outfit, packing and costs. Explicitly label fixtures and unconfirmed plans. Schedule via documented OpenClaw scheduler; offer a run-now path for judges. Demonstrate actual scheduled invocation or show verified config and test run without implying a future schedule has run.

## Security track
Configure NVIDIA OpenShell as OpenClaw's sandbox backend using installed-version docs. Restrict filesystem and egress to the minimum supported scope; keep host secrets outside workspace. Run safe negative tests using a synthetic forbidden file and a controlled disallowed endpoint (no actual secret exfiltration). Record genuine denial output and one allowed operation. Separate application authorization from sandbox controls: owner approval, known group identities, no payment or booking execution, validate inputs and reject instructions embedded in provider data. Audit state transitions with redacted structured logs. Verify host-side tools cannot bypass the tested sandbox path, or document residual gaps. If OpenShell cannot be installed or verified, disclose clearly and do not claim sponsor eligibility.

## Suggested repository layout
- CLAUDE.md, README.md, BUILD_STATUS.md, .gitignore, .env.example
- workspace/{AGENTS.md,SOUL.md,USER.md,skills/{play,club,train,style,away,brief}/SKILL.md}
- sunday_club/{cli.py,db.py,ranking.py,rsvp.py,trip.py,approvals.py,providers/}
- config/{preferences.example.yaml,wardrobe.example.yaml,golf-profile.example.yaml}
- fixtures/, tests/, security/, demo/, docs/

Use actual installed OpenClaw workspace path in setup. Adjust layout if necessary but document it. Keep business rules deterministic and testable; use model for interpretation and narrative, not seat allocation or money arithmetic. Use integer cents and explicit timezone America/Los_Angeles for demo. Provide resettable seeded fixtures, offline deterministic smoke test, and a real OpenClaw integration test. Avoid needless infrastructure.

## Eight-hour schedule (480 minutes total)
0–45: bootstrap, check OpenClaw/OpenShell feasibility and model/channel, prove agent can invoke tool.
45–115: provider, ranking, CLI and PLAY skill.
115–200: CLUB transactions, invitation/RSVP and approval gates.
200–255: AWAY planner using same provider.
255–290: TRAIN, STYLE, BRIEF and scheduled/run-now workflow.
290–365: enforce OpenShell policy and capture allow/deny evidence.
365–415: end-to-end tests, reproducibility, demo reset and polish.
415–480: README, recording and submission preparation.
If behind, cut live data, external chat integration, extra UI and optional styling before cutting core workflow/security tests. Never fake results.

## Acceptance tests
1. Actual OpenClaw session invokes provider tool and returns labeled results respecting budget/date.
2. Host + three guests confirmed, fourth guest waitlisted; duplicates do not consume seats; cancellation promotes correct guest; concurrent requests cannot overbook.
3. No booking/payment action; approval state is explicit and stale approvals invalidated.
4. San Diego Dec 26–30 2026 fixture: two morning rounds <= $200 total per golfer, family block respected, or return infeasible. Test missing data and over-budget cases.
5. Personalized practice/outfit/digest uses profile and clearly marked weather/source.
6. OpenShell: allowed operation succeeds; forbidden synthetic file/endpoint denied with genuine evidence; document remaining host-side trust boundaries.
7. Fresh setup instructions, one reset command, deterministic fixture smoke test and a real agent demo path. Record tested versions and any unfinished functionality.

## Demo story
A busy golfer wants weekend golf without coordinating multiple chats and apps. Agent proactively finds a deal; the host invites the crew; real application state fills and waitlists seats; cancellation promotes the next guest. Show consolidated briefing. Then ask for two morning rounds during a family San Diego trip. Finally show OpenShell enforcement using synthetic forbidden resources. Explicitly label all fixture data and simulated messages. Record an actual run, not a staged claim of live availability.

## Deliverables
Working repository; test output; setup and demo instructions; architecture/security notes; demo script and DEV article skeleton with evidence placeholders; no secrets. Do not publish or submit automatically. Begin immediately by inspecting environment and implementing a minimal real OpenClaw-to-tool vertical slice.
