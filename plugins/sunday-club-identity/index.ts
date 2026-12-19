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
import { execFile } from "node:child_process";
import { randomBytes } from "node:crypto";
import { appendFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";
import { admit, DENIAL_TEXT, NoticeLimiter, pseudonym, type Allowlist } from "./gate.ts";

// Operator files, all outside the agent's workspace and sandbox. OpenClaw builds
// the plugin in a temporary directory, so the repository location comes from the
// plugin's config (plugins.entries.sunday-club-identity.config.repoRoot), set by
// scripts/telegram_setup.sh. Until it is set, every chat sender is refused.
let REPO = process.env.SUNDAY_CLUB_REPO ?? "";
const identitiesPath = () => process.env.SUNDAY_CLUB_IDENTITIES
  ?? (REPO ? join(REPO, "config", "channel-identities.json") : "");
const toolBin = () => join(REPO, "bin", "sunday-club");
const STATE_DIR = process.env.SUNDAY_CLUB_ACCESS_DIR ?? join(homedir(), ".sunday-club");
const ACCESS_LOG = join(STATE_DIR, "access.jsonl");
const limiter = new NoticeLimiter();

// live_lookup: the only network path the agent has. It runs here, on the operator
// side, with fixed arguments; the Python tool it calls may reach two public hosts
// only (weather.gov forecast API, OpenStreetMap Overpass). The sandbox keeps no egress.
let lookups: number[] = [];
function runLive(args: string[]): Promise<string> {
  const now = Date.now();
  lookups = lookups.filter((t) => now - t < 3_600_000);
  if (lookups.length >= 40) {
    return Promise.resolve(JSON.stringify({ ok: false, error: { code: "lookup_rate_limited",
      message: "too many live lookups this hour; use the saved results" } }));
  }
  lookups.push(now);
  return new Promise((resolve) => {
    execFile(toolBin(), ["live", ...args], { timeout: 150_000, maxBuffer: 2_000_000 },
      (err, stdout) => resolve(stdout && stdout.trim().startsWith("{") ? stdout
        : JSON.stringify({ ok: false, error: { code: "live_lookup_failed",
            message: (err ? String(err.message).slice(0, 200) : "no output")
              + ` [bin exists: ${existsSync(toolBin())}; code: ${(err as any)?.code}]` } })));
  });
}

function allowlist(): Allowlist {
  try { return JSON.parse(readFileSync(identitiesPath(), "utf8")); } catch { return null; }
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
    const configured = (api.pluginConfig as Record<string, unknown> | undefined)?.repoRoot;
    if (typeof configured === "string" && configured.startsWith("/")) REPO = configured;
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
    api.registerTool({
      name: "live_lookup",
      description: "Look up REAL data from public sources, outside the sandbox. kind=courses: real golf "
        + "courses near the owner's home point (OpenStreetMap; names and locations only, never tee times "
        + "or prices). kind=weather: the National Weather Service forecast for one looked-up course on "
        + "one date (about 7 days ahead at most). Results are saved; read them afterwards with "
        + "`sunday-club play courses` and `sunday-club weather show`.",
      parameters: {
        type: "object", additionalProperties: false, required: ["kind"],
        properties: {
          kind: { type: "string", enum: ["courses", "weather"] },
          course: { type: "string", description: "course name (weather only)" },
          date: { type: "string", description: "YYYY-MM-DD (weather only)" },
        },
      },
      async execute(_id: string, params: { kind?: string; course?: string; date?: string }) {
        let args: string[] | null = null;
        if (params?.kind === "courses") args = ["courses"];
        else if (params?.kind === "weather" && typeof params.course === "string"
          && /^[\w .,'&()-]{2,80}$/.test(params.course)
          && typeof params.date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(params.date)) {
          args = ["weather", "--course", params.course, "--date", params.date];
        }
        const text = args ? await runLive(args) : JSON.stringify({ ok: false, error: {
          code: "usage", message: "kind=courses, or kind=weather with course and date (YYYY-MM-DD)" } });
        return { content: [{ type: "text", text }] };
      },
    });

    api.on("before_tool_call", (event, ctx) => {
      const sender = ctx?.requester?.senderId;
      const channel = ctx?.requester?.channel;
      if (/(^|__)live_lookup$/.test(String(event.toolName))) {
        // Chat guests are RSVP-only: live lookups are for the host (and operator runs).
        let decision;
        try { decision = admit(allowlist(), channel, sender ? String(sender) : undefined); }
        catch { decision = { admit: false as const }; }
        if (!decision.admit || decision.role === "guest") {
          return { block: true, blockReason: "live lookups are for the host" };
        }
        return;
      }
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
