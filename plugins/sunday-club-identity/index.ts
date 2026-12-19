// Operator-side OpenClaw plugin (runs in the Gateway, outside the sandbox and
// outside the model). For every exec tool call it sets
// OPENCLAW_CHANNEL_CONTEXT from the sender the Gateway itself verified for
// this run, and removes any value the model tried to supply. The Sunday Club
// tool reads that variable to decide who is acting.
//
// Why a plugin: OpenClaw 2026.12.14 documents this variable for
// channel-origin runs, but its Telegram channel does not put the sender id
// into the context that feeds it, so on Telegram the variable was never set.
import { appendFileSync } from "node:fs";
import { definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";

const VAR = "OPENCLAW_CHANNEL_CONTEXT";
const EXEC_TOOLS = /(^|__)(exec|sandbox_exec)$/;
const DEBUG_LOG = process.env.SUNDAY_CLUB_IDENTITY_DEBUG; // path; names only, no ids

export default definePluginEntry({
  id: "sunday-club-identity",
  name: "Sunday Club sender identity",
  description: "Bind the tool's acting identity to the Gateway-verified chat sender.",
  register(api) {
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
