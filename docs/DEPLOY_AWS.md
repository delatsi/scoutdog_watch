# Running The Sunday Club on a small AWS instance

Status: **written, not yet run.** The scripts were syntax-checked and reuse the
setup that works in the build container, but nothing here has been executed on
EC2 or on ARM. Expect first-run fixes. Why a VM: the Gateway must stay up to poll
Telegram and run the scheduler, and OpenShell needs a Docker daemon, which rules
out Vercel and Fargate.

Cost (us-west-2, on demand, approximate): t4g.medium about $0.034/hour, roughly
$25 a month if left running, plus about $2.40 a month for 30 GB of disk. Stop or
terminate it after the judging period.

## 1. Launch (AWS console, about five minutes)

EC2 > Launch instance:

- Name: `sunday-club`
- Image: **Ubuntu Server 24.04 LTS**, architecture **64-bit (Arm)**
- Instance type: **t4g.medium** (4 GB memory)
- Key pair: create or choose one (you need it to connect)
- Network: allow **SSH from "My IP" only**. Nothing else inbound: the bot polls
  Telegram outward and needs no open port.
- Storage: **30 GB gp3**
- Advanced details > User data: paste the whole of `deploy/ec2-user-data.sh`

Launch, wait about four minutes, then connect:

```bash
ssh -i <your-key.pem> ubuntu@<public-ip>
tail -2 /var/log/sunday-club-bootstrap.log      # expect "bootstrap complete"
```

## 2. Install (on the instance)

The repository is private, so sign in to GitHub first (device code):

```bash
gh auth login                                   # GitHub.com, HTTPS, browser/device code
gh repo clone delatsi/scoutdog_watch && cd scoutdog_watch
git checkout claude/zealous-einstein-4mitho
deploy/install.sh
```

`deploy/install.sh` asks for:

1. the Telegram bot token (typed hidden; saved to `~/.sunday-club/env`, mode 600);
2. your numeric Telegram user id (saved to the git-ignored `config/channel-identities.json`);
3. a ChatGPT device-code sign-in for the model (sign-ins are per machine).

It then builds the sandbox image, configures OpenClaw with OpenShell, enables
the private-beta gate, creates the two scheduled jobs and installs a systemd
unit plus a five-minute watch timer.

## 3. Check

```bash
systemctl status sunday-club.service --no-pager | head -5
openclaw --profile sundayclub channels status --probe | grep -i telegram
scripts/smoke.sh && security/run_evidence.sh     # optional: re-prove the sandbox denials on this host
```

Then message the bot from your phone.

## Things to know

- **One poller per bot.** Telegram delivers a bot's messages to a single
  listener. Once this instance is up, the build container's Gateway must stay
  off (it is off whenever that container is idle; do not restart it there).
- **Fallback model.** The paid Requesty fallback was wired through the build
  environment's network secret. On this host only the ChatGPT model is
  configured unless you export a real `REQUESTY_API_KEY` in `~/.sunday-club/env`.
- **State.** The SQLite database and saved lookups live in `workspace/data/` on
  the instance disk. `scripts/reset.sh` clears them.
- **Guests.** Add their numeric ids to `config/channel-identities.json` and rerun
  `scripts/telegram_setup.sh` (this resets the demo data).
- **Unverified on this platform:** the ARM OpenShell package and sandbox image,
  whether the OpenShell package installs its own service (the scripts start the
  gateway themselves either way), and memory headroom at 4 GB.
