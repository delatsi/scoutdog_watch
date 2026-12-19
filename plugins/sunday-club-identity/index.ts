// Operator-side OpenClaw plugin (runs in the Gateway, outside the sandbox and
// outside the model). For every exec tool call it sets
// OPENCLAW_CHANNEL_CONTEXT from the sender the Gateway itself verified for
// this run, and removes any value the model tried to supply. The Sunday Club
// tool reads that variable to decide who is acting.
//
// Why a plugin: OpenClaw 2026.12.14 documents this variable for
// channel-origin runs, but its Telegram channel does not put the sender id
// into the context that feeds it, so on Telegram the variable was never set.
//
// It is also the private-beta door: before_dispatch runs for every inbound chat
// message before any model or tool is involved. Accounts that are not in the
// operator's allowlist get one fixed notice and the message goes no further.
import { randomBytes } from "node:crypto";
import { appendFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";
import { admit, DENIAL_TEXT, NoticeLimiter, pseudonym, type Allowlist } from "./gate.ts";

// Operator files, all outside the agent's workspace and sandbox.
const IDENTITIES = process.env.SUNDAY_CLUB_IDENTITIES
  ?? join(dirname(fileURLToPath(import.meta.url)), "..", "..", "config", "channel-identities.json");
const STATE_DIR = process.env.SUNDAY_CLUB_ACCESS_DIR ?? join(homedir(), ".sunday-club");
const ACCESS_LOG = join(STATE_DIR, "access.jsonl");
const limiter = new NoticeLimiter();

function allowlist(): Allowlist {
  try { return JSON.parse(readFileSync(IDENTITIES, "utf8")); } catch { return null; }
}
function salt(): string {
  const p = join(STATE_DIR, "access-log.salt");
  mkdirSync(STATE_DIR, { recursive: true, mode: 0o700 });
  if (!existsSync(p)) writeFileSync(p, randomBytes(32).toString("hex"), { mode: 0o600 });
  return readFileSync(p, "utf8").trim();
}

const VAR = "OPENCLAW_CHANNEL_CONTEXT";
const EXEC_TOOLS = /(^|__)(exec|sandbox_exec)$/;
const DEBUG_LOG = process.env.SUNDAY_CLUB_IDENTITY_DEBUG; // path; names only, no ids

export default definePluginEntry({
  id: "sunday-club-identity",
  name: "Sunday Club sender identity",
  description: "Bind the tool's acting identity to the Gateway-verified chat sender.",
  register(api) {
    api.on("before_dispatch", (event, ctx) => {
      const channel = event?.channel ?? ctx?.channelId;
      const sender = event?.senderId ?? ctx?.senderId;
      let decision;
      try { decision = admit(allowlist(), channel, sender); }
      catch { decision = { admit: false as const, reason: "allowlist_unavailable" as const }; }
      if (decision.admit) return;
      // Denied: no model, no tools. Record that it happened, never what was said or by whom.
      let notify = false;
      try {
        const who = pseudonym(salt(), channel, sender);
        notify = !event?.isGroup && limiter.shouldNotify(who);
        appendFileSync(ACCESS_LOG, JSON.stringify({
          ts: new Date().toISOString(), event: "access.denied", channel,
          sender: `anon-${who}`, chat: event?.isGroup ? "group" : "direct",
          reason: decision.reason, notice_sent: notify,
        }) + "\n", { mode: 0o600 });
      } catch { /* logging must never open the door */ }
      return notify ? { handled: true, text: DENIAL_TEXT } : { handled: true };
    });
    api.on("before_tool_call", (event, ctx) => {
      const sender = ctx?.requester?.senderId;
      const channel = ctx?.requester?.channel;
      if (DEBUG_LOG) {
        try {
          appendFileSync(DEBUG_LOG, JSON.stringify({
            tool: event.toolName, kind: event.toolKind, channel,
            hasSender: Boolean(sender), paramKeys: Object.keys(event.params ?? {}),
          }) + "\n");
        } catch { /* debugging aid only */ }
      }
      if (!EXEC_TOOLS.test(String(event.toolName)) || event.toolKind === "code_mode_exec") return;
      const params = { ...(event.params ?? {}) } as Record<string, unknown>;
      const env = { ...((params.env as Record<string, string>) ?? {}) };
      delete env[VAR];
      if (sender && channel && channel !== "webchat") {
        env[VAR] = JSON.stringify({ sender: { id: String(sender) } });
      }
      params.env = env;
      return { params };
    });
  },
});
