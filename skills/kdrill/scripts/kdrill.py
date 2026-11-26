#!/usr/bin/env python3
"""State + spaced-repetition bookkeeping for the /kdrill skill. Stdlib only."""
import json, os, sys, random, argparse, subprocess, shutil
from datetime import datetime, date, timedelta

STATE = os.path.expanduser("~/.claude/kdrill/state.json")
BOX_DAYS = {1: 1, 2: 2, 3: 4, 4: 8, 5: 16}

def load():
    if not os.path.exists(STATE):
        return {"settings": {"interval": "2h", "start_hour": 9, "end_hour": 22, "notify": True},
                "sources": {}, "cards": [], "pending": None, "log": {}, "last_source": None}
    with open(STATE) as f:
        return json.load(f)

def save(s):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(s, f, indent=2, ensure_ascii=False)
    os.replace(tmp, STATE)

def today(): return date.today().isoformat()
def out(o): print(json.dumps(o, indent=2, ensure_ascii=False))

def cmd_settings(a):
    s = load()
    for k in ("interval", "start_hour", "end_hour", "tty"):
        v = getattr(a, k)
        if v is not None: s["settings"][k] = v
    if a.notify is not None: s["settings"]["notify"] = a.notify == "on"
    save(s); out(s["settings"])

def cmd_sources(a):
    s = load()
    out([{"url": u, **m, "cards": sum(1 for c in s["cards"] if c["source"] == u)} for u, m in s["sources"].items()])

def cmd_set_cards(a):
    """Replace the card set of one source; keeps box/history of cards whose id survives."""
    s = load()
    payload = json.load(open(a.file))
    url = payload["url"]
    old = {c["id"]: c for c in s["cards"] if c["source"] == url}
    new = []
    for c in payload["cards"]:
        prev = old.get(c["id"], {})
        new.append({"id": c["id"], "source": url, "topic": c["topic"], "type": c.get("type", "explain"),
                    "question": c["question"], "key_points": c["key_points"],
                    "box": prev.get("box", 1), "due": prev.get("due", today()), "history": prev.get("history", [])})
    s["cards"] = [c for c in s["cards"] if c["source"] != url] + new
    s["sources"][url] = {"title": payload.get("title", url), "last_edited": payload.get("last_edited"),
                         "synced_at": datetime.now().isoformat(timespec="seconds")}
    if s["pending"] and s["pending"]["card_id"] not in {c["id"] for c in s["cards"]}:
        s["pending"] = None
    save(s); out({"source": url, "cards": len(new), "kept_progress": len(set(old) & {c["id"] for c in new})})

def cmd_remove_source(a):
    s = load()
    s["sources"].pop(a.url, None)
    s["cards"] = [c for c in s["cards"] if c["source"] != a.url]
    if s["pending"] and not find(s, s["pending"]["card_id"]):
        s["pending"] = None
    save(s); out({"removed": a.url})

def cmd_next(a):
    s = load(); st = s["settings"]; now = datetime.now()
    if s["pending"] and not a.force:
        return out({"status": "PENDING", "card": find(s, s["pending"]["card_id"])})
    if not a.force:
        if not (st["start_hour"] <= now.hour < st["end_hour"]):
            return out({"status": "OUTSIDE_HOURS"})
    if a.source:
        pool = [c for c in s["cards"] if a.source in c["source"] or a.source.lower() in s["sources"][c["source"]]["title"].lower()]
    else:
        pool = s["cards"]
    due = [c for c in pool if c["due"] <= today()]
    if not due:
        if not a.force: return out({"status": "NONE_DUE"})
        due = pool
    if not due: return out({"status": "NO_CARDS"})
    lo = min(c["box"] for c in due)
    cands = [c for c in due if c["box"] == lo]
    other = [c for c in cands if c["source"] != s.get("last_source")]
    card = random.choice(other or cands)
    s["pending"] = {"card_id": card["id"], "asked_at": now.isoformat(timespec="seconds")}
    s["last_source"] = card["source"]
    save(s)
    out({"status": "ASK", "card": card, "source_title": s["sources"][card["source"]]["title"]})

def find(s, cid): return next((c for c in s["cards"] if c["id"] == cid), None)

def cmd_grade(a):
    s = load()
    if not s["pending"]: return out({"error": "no pending question"})
    c = find(s, s["pending"]["card_id"])
    if a.score <= 1: c["box"] = 1
    elif a.score == 3: c["box"] = min(5, c["box"] + 1)
    c["due"] = (date.today() + timedelta(days=BOX_DAYS[c["box"]])).isoformat()
    c["history"].append({"at": datetime.now().isoformat(timespec="seconds"), "score": a.score})
    s["log"][today()] = s["log"].get(today(), 0) + 1
    s["pending"] = None
    save(s); out({"card": c["id"], "score": a.score, "box": c["box"], "next_due": c["due"]})

def cmd_skip(a):
    s = load(); s["pending"] = None; save(s); out({"status": "cleared"})

def cmd_notify(a):
    """macOS notification for the pending card (shown even when the terminal is focused)."""
    s = load()
    if not s["pending"]: return out({"error": "no pending question"})
    c = find(s, s["pending"]["card_id"])
    if not s["settings"].get("notify", True):
        return out({"started": False, "error": "notifications are off"})
    if sys.platform != "darwin" or not shutil.which("osascript"):
        return out({"started": False, "error": "notifications are macOS-only"})
    title = "🧠 kdrill · " + c["topic"]
    tty = s["settings"].get("tty") or ""
    script = """on run argv
try
  tell application "Terminal"
    if frontmost and (tty of selected tab of front window) is (item 3 of argv) then return
  end tell
end try
set r to display dialog (item 2 of argv) with title (item 1 of argv) buttons {"Later", "Answer"} default button "Answer" giving up after 600
if button returned of r is "Answer" then
  tell application "Terminal"
    activate
    repeat with w in windows
      try
        repeat with t in tabs of w
          if tty of t is (item 3 of argv) then
            set selected of t to true
            set index of w to 1
          end if
        end repeat
      end try
    end repeat
  end tell
end if
end run"""
    subprocess.Popen(["osascript", "-e", script, title, c["question"], tty],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    # Runs in the background (the dialog waits for a click), so delivery can't be confirmed here.
    out({"started": True})

def cmd_tabs(a):
    """List Terminal tabs (tty | title) so the session's tab can be saved with settings --tty."""
    script = 'tell application "Terminal"\nset out to ""\nrepeat with w in windows\ntry\nrepeat with t in tabs of w\nset out to out & (tty of t) & " | " & (custom title of t) & linefeed\nend repeat\nend try\nend repeat\nreturn out\nend tell'
    print(subprocess.run(["osascript", "-e", script], capture_output=True, text=True).stdout.strip())

def cmd_stats(a):
    s = load(); cards = s["cards"]
    per_src = {}
    for c in cards:
        t = s["sources"][c["source"]]["title"]
        d = per_src.setdefault(t, {"cards": 0, "due": 0, "mastered(box>=4)": 0, "struggling(box1,answered)": 0})
        d["cards"] += 1
        d["due"] += c["due"] <= today()
        d["mastered(box>=4)"] += c["box"] >= 4
        d["struggling(box1,answered)"] += c["box"] == 1 and bool(c["history"])
    weak = sorted([c for c in cards if c["history"]], key=lambda c: (sum(h["score"] for h in c["history"]) / len(c["history"])))[:5]
    out({"settings": {"notify": True, **s["settings"]}, "asked_today": s["log"].get(today(), 0), "pending": s["pending"],
         "by_source": per_src, "weakest": [{"topic": c["topic"], "avg": round(sum(h["score"] for h in c["history"]) / len(c["history"]), 2)} for c in weak],
         "streak_days": streak(s["log"])})

def streak(log):
    n, d = 0, date.today()
    if not log.get(d.isoformat()): d -= timedelta(days=1)
    while log.get(d.isoformat()): n += 1; d -= timedelta(days=1)
    return n

p = argparse.ArgumentParser(); sp = p.add_subparsers(dest="cmd", required=True)
x = sp.add_parser("settings"); x.add_argument("--interval"); x.add_argument("--tty"); x.add_argument("--start-hour", dest="start_hour", type=int); x.add_argument("--end-hour", dest="end_hour", type=int); x.add_argument("--notify", choices=["on", "off"]); x.set_defaults(f=cmd_settings)
sp.add_parser("sources").set_defaults(f=cmd_sources)
x = sp.add_parser("set-cards"); x.add_argument("file"); x.set_defaults(f=cmd_set_cards)
x = sp.add_parser("remove-source"); x.add_argument("url"); x.set_defaults(f=cmd_remove_source)
x = sp.add_parser("next"); x.add_argument("--force", action="store_true"); x.add_argument("--source"); x.set_defaults(f=cmd_next)
x = sp.add_parser("grade"); x.add_argument("score", type=int, choices=[0, 1, 2, 3]); x.set_defaults(f=cmd_grade)
sp.add_parser("skip").set_defaults(f=cmd_skip)
sp.add_parser("stats").set_defaults(f=cmd_stats)
sp.add_parser("notify").set_defaults(f=cmd_notify)
sp.add_parser("tabs").set_defaults(f=cmd_tabs)
a = p.parse_args(); a.f(a)
