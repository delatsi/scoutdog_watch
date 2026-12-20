#!/usr/bin/env python3
"""Render one OpenClaw session trajectory as a self-contained HTML timeline.

Usage:
  openclaw --profile sundayclub sessions export-trajectory --agent main \
      --session-key <key> --output <name>        # writes .openclaw/trajectory-exports/<name>
  scripts/trace_view.py .openclaw/trajectory-exports/<name> out.html "Title"

Only the prompt, tool names, tool arguments, a short result summary, timings,
the model name and the final reply are copied. Account names, auth profiles,
sender ids and the system prompt are left out; long digit runs are masked.
"""
import html
import json
import re
import sys
from datetime import datetime

WHERE = {
    "skills_read": ("gateway", "OpenClaw Gateway", "reads the skill's instructions"),
    "live_lookup": ("operator", "Operator-side tool (outside the sandbox)",
                    "the only network path: two public hosts"),
    "sandbox_exec": ("sandbox", "OpenShell sandbox (no network)", "runs the sunday-club tool"),
}


def mask(text: str) -> str:
    return re.sub(r"\d{9,}", "•••", str(text))


def ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def summarise(text: str) -> str:
    """A few provenance fields from a JSON tool result, else its first line."""
    try:
        d = json.loads(text)
    except ValueError:
        if text.startswith("Skill location"):
            return "skill instructions loaded"
        return mask(" ".join(text.split())[:140])
    keep = []
    for k in ("data_status", "source", "retrieved_at", "served_from", "place", "date",
              "high_f", "low_f", "rain_chance_pct", "wind_mph", "summary", "label"):
        if k in d and d[k] is not None:
            keep.append(f"{k}: {d[k]}")
    if isinstance(d.get("courses"), list):
        keep.append(f"courses: {len(d['courses'])} (first: {d['courses'][0]['course_name']})")
    if isinstance(d.get("options"), list):
        keep.append(f"options: {len(d['options'])}")
    if isinstance(d.get("error"), dict):
        keep.append(f"error: {d['error'].get('code')}")
    return mask("; ".join(keep) or "ok")


def load(folder: str) -> dict:
    rows = [json.loads(l) for l in open(f"{folder}/events.jsonl") if l.strip()]
    out = {"steps": [], "prompt": "", "reply": "", "model": "", "start": None, "end": None}
    calls = {}
    for r in rows:
        d, kind = r.get("data") or {}, r["type"]
        if kind == "session.started":
            out["model"] = f"{r.get('provider')}/{r.get('modelId')}"
            out["start"] = ts(r["ts"])
        elif kind == "session.ended":
            out["end"] = ts(r["ts"])
        elif kind == "user.message" and not out["prompt"]:
            c = d.get("message", {}).get("content")
            out["prompt"] = c if isinstance(c, str) else " ".join(
                p.get("text", "") for p in c or [] if isinstance(p, dict))
        elif kind == "model.completed":
            out["reply"] = (d.get("assistantTexts") or [""])[-1]
        elif kind == "tool.call" and "threadId" in d and d.get("name") in WHERE:
            calls[d["toolCallId"]] = {"name": d["name"], "args": d.get("arguments") or {},
                                      "start": ts(r["ts"])}
        elif kind == "tool.result" and "threadId" in d and d.get("toolCallId") in calls:
            c = calls.pop(d["toolCallId"])
            text = " ".join(i.get("text", "") for i in d.get("contentItems") or [])
            out["steps"].append({**c, "end": ts(r["ts"]), "ok": bool(d.get("success")),
                                 "result": summarise(text)})
    out["steps"].sort(key=lambda s: s["start"])
    return out


CSS = """
:root{--bg:#fbfaf7;--fg:#1d2420;--mute:#5d6a63;--line:#d9ddd6;--card:#fff;
--gateway:#2f6f4f;--operator:#b3541e;--sandbox:#2b5c8a;--ok:#2f6f4f;--bad:#a12b2b}
@media(prefers-color-scheme:dark){:root{--bg:#141a17;--fg:#e8ece9;--mute:#9aa8a0;--line:#2c3631;
--card:#1b2320;--gateway:#6cc394;--operator:#f0965a;--sandbox:#7fb4e6;--ok:#6cc394;--bad:#f08080}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:980px;margin:0 auto;padding:32px 20px 56px}
h1{font-size:24px;margin:0 0 4px}.sub{color:var(--mute);margin:0 0 24px}
.meta{display:flex;flex-wrap:wrap;gap:8px 24px;color:var(--mute);font-size:13px;margin-bottom:20px}
.meta b{color:var(--fg);font-weight:600}
.bubble{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;
margin:0 0 20px;white-space:pre-wrap}.bubble small{display:block;color:var(--mute);
text-transform:uppercase;letter-spacing:.06em;font-size:11px;margin-bottom:6px}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:13px;margin:0 0 10px}
.dot{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px}
.axis{position:relative;height:18px;margin-left:44px;color:var(--mute);font-size:11px}
.axis span{position:absolute;transform:translateX(-50%)}
.step{display:grid;grid-template-columns:44px 1fr;margin:0 0 14px}
.n{color:var(--mute);font-variant-numeric:tabular-nums;padding-top:2px}
.track{position:relative;height:10px;background:var(--line);border-radius:5px;margin:6px 0 8px}
.bar{position:absolute;top:0;height:10px;border-radius:5px;min-width:4px}
.head{display:flex;flex-wrap:wrap;gap:4px 12px;align-items:baseline}
.where{font-weight:600}.dur{color:var(--mute);font-size:13px;font-variant-numeric:tabular-nums}
code{font:13px ui-monospace,SFMono-Regular,Menlo,monospace;background:var(--card);
border:1px solid var(--line);border-radius:6px;padding:2px 6px;overflow-wrap:anywhere}
.res{color:var(--mute);font-size:13px;margin-top:6px;overflow-wrap:anywhere}
.res b{color:var(--ok)}.res b.bad{color:var(--bad)}
footer{color:var(--mute);font-size:12px;margin-top:28px;border-top:1px solid var(--line);padding-top:12px}
"""


def bold(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)


def render(t: dict, title: str) -> str:
    e = html.escape
    total = max((t["end"] - t["start"]).total_seconds(), 0.001)
    rows = []
    for i, s in enumerate(t["steps"], 1):
        key, where, what = WHERE[s["name"]]
        left = (s["start"] - t["start"]).total_seconds() / total * 100
        width = max((s["end"] - s["start"]).total_seconds() / total * 100, 0.6)
        dur = (s["end"] - s["start"]).total_seconds()
        args = s["args"].get("command") or json.dumps(s["args"])
        rows.append(
            f'<div class="step"><div class="n">{i}</div><div>'
            f'<div class="head"><span class="where" style="color:var(--{key})">{e(where)}</span>'
            f'<span class="dur">+{(s["start"] - t["start"]).total_seconds():.1f}s, took {dur:.1f}s</span></div>'
            f'<div class="track"><div class="bar" style="left:{left:.2f}%;width:{width:.2f}%;'
            f'background:var(--{key})"></div></div>'
            f'<code>{e(s["name"])} {e(mask(args))}</code>'
            f'<div class="res"><b class="{"" if s["ok"] else "bad"}">{"ok" if s["ok"] else "failed"}</b>'
            f' {e(s["result"])}</div></div></div>')
    ticks = "".join(f'<span style="left:{p}%">{total * p / 100:.0f}s</span>' for p in (0, 25, 50, 75, 100))
    legend = "".join(f'<span><i class="dot" style="background:var(--{k})"></i>{e(w)}: {e(d)}</span>'
                     for k, w, d in dict.fromkeys(WHERE.values()))
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title>
<style>{CSS}</style></head><body><main>
<h1>{e(title)}</h1><p class="sub">One real agent turn, drawn from OpenClaw's own session trajectory.</p>
<div class="meta"><span><b>Started</b> {t["start"].strftime("%Y-%m-%d %H:%M:%S")} UTC</span>
<span><b>Duration</b> {total:.1f}s</span><span><b>Model</b> {e(t["model"])}</span>
<span><b>Tool calls</b> {len(t["steps"])}</span></div>
<div class="bubble"><small>Request</small>{e(mask(t["prompt"]))}</div>
<div class="legend">{legend}</div><div class="axis">{ticks}</div>{"".join(rows)}
<div class="bubble"><small>Reply sent</small>{bold(e(mask(t["reply"])))}</div>
<footer>Generated by scripts/trace_view.py from an exported OpenClaw trajectory. Shown: request, tool names
and arguments, a short result summary, timings, model and reply. Left out: system prompt, account and
sender details. Time between bars is the model deciding what to do next.</footer></main></body></html>"""


if __name__ == "__main__":
    folder, dest, title = sys.argv[1], sys.argv[2], sys.argv[3]
    open(dest, "w").write(render(load(folder), title))
    print("wrote", dest)
