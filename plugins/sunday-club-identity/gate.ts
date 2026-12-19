// Private-beta admission, as pure functions so they can be tested without a Gateway.
import { createHmac } from "node:crypto";

export const DENIAL_TEXT =
  "The Sunday Club is currently in private beta. Ask the host for an invitation.";

// Runs that do not come from a chat account (operator CLI, scheduler, local UI).
const INTERNAL_CHANNELS = new Set(["", "webchat", "cli", "internal", "cron", "local"]);

export type Admission =
  | { admit: true; role: "host" | "guest" | "internal" }
  | { admit: false; reason: "not_allowlisted" | "no_sender" | "allowlist_unavailable" };

export type Allowlist = { channel: string; identities: Record<string, string> } | null;

export function admit(list: Allowlist, channel: string | undefined, senderId: string | undefined): Admission {
  const ch = String(channel ?? "").toLowerCase();
  if (INTERNAL_CHANNELS.has(ch)) return { admit: true, role: "internal" };
  // Anything that arrives from a chat network is refused unless we can prove it is listed.
  if (!list || typeof list.identities !== "object") return { admit: false, reason: "allowlist_unavailable" };
  if (!senderId) return { admit: false, reason: "no_sender" };
  if (ch !== String(list.channel).toLowerCase()) return { admit: false, reason: "not_allowlisted" };
  const player = Object.hasOwn(list.identities, String(senderId)) ? list.identities[String(senderId)] : undefined;
  if (!player) return { admit: false, reason: "not_allowlisted" };
  return { admit: true, role: player === "sam" ? "host" : "guest" };
}

// A keyed hash lets repeated attempts by one account be counted without storing the account id.
export function pseudonym(salt: string, channel: string | undefined, senderId: string | undefined): string {
  return createHmac("sha256", salt).update(`${channel ?? ""}:${senderId ?? ""}`).digest("hex").slice(0, 12);
}

// One denial notice per account per window, so the bot cannot be used to send repeated messages.
export class NoticeLimiter {
  private last = new Map<string, number>();
  private windowMs: number;
  private max: number;
  constructor(windowMs = 10 * 60 * 1000, max = 2000) { this.windowMs = windowMs; this.max = max; }
  shouldNotify(key: string, now = Date.now()): boolean {
    const prev = this.last.get(key);
    if (prev !== undefined && now - prev < this.windowMs) return false;
    if (this.last.size >= this.max) this.last.delete(this.last.keys().next().value as string);
    this.last.set(key, now);
    return true;
  }
}
