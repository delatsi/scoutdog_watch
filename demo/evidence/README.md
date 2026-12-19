# Scheduler and Telegram delivery evidence

All recommendations use fixture (sample) data, labelled as such in the message.
The owner's Telegram id is redacted; the bot token appears nowhere.
Times are UTC; Pacific time is UTC-8.

## Two discovery deliveries, two different triggers

| | Run-now (manual) | Fired by the scheduler |
|---|---|---|
| File | `discovery-delivered-to-telegram.json` | `scheduled-discovery-run-record.json` |
| Job | `sunday-club-deal-discovery` (weekly cron, Wed 9:00 am PT) | `sunday-club-discovery-scheduled-proof` (one-shot) |
| How it started | `openclaw automations run` by the operator | No run command. The Gateway's scheduler started it at the job's `schedule.at` time |
| Run id | `cron-request.2a30e889-…` (request-initiated) | `cron:0dd6ec4c-…:1797663415083:cron-slot-v1.…` (scheduler slot) |
| Scheduled for | n/a | 2026-12-19T06:56:55.065Z (`scheduled-discovery-job-definition.json`) |
| Started | 2026-12-19T02:52:08.068Z | 2026-12-19T06:56:55.083Z (18 ms after the scheduled time) |
| Finished | 02:52:24Z, status ok | 06:57:19Z, status ok |
| Delivery | delivered, Telegram message id 6 | delivered, Telegram message id 13 |
| On the phone | 6:52 PM PT, Dec 18 | 10:57 PM PT, Dec 18 |

The one-shot job was created at 06:52:56Z (`scheduled-discovery-gateway-log.txt`,
`createdAtMs` in the job definition) with the same message and delivery target as
the weekly job, then left alone for four minutes.

## How to match a screenshot to a record

The `delivery.receipts[].messageId` in each run record is the id Telegram returned
when the bot sent the message. The `summary` field holds the exact text sent.
A screenshot of the 10:57 PM PT message whose text matches that `summary`
corresponds to the scheduler-fired run.

## What this does and does not show

- Shown: the OpenClaw Gateway scheduler started an agent turn at a scheduled time
  with no operator command, the agent produced a ranked recommendation, and the
  Gateway recorded a successful Telegram send with a message id.
- Shown separately: `weekly-brief-scheduled-run.json` is a recurring cron job that
  fired at its own cron time (no chat delivery requested for that job).
- Not shown: the weekly discovery job firing at its own cron time. Its next slot is
  Wed 2026-12-23 17:00Z; only its run-now path has been exercised.
- The Telegram message id comes from OpenClaw's delivery receipt. The Bot API has
  no call to read back sent messages, so the receipt and the screenshot are the
  two sides of the match.
- The Gateway log has a line for the job being added but does not log each cron
  run; the run record is the scheduler's own history (`openclaw automations runs`).
