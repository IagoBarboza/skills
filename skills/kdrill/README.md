# kdrill - Knowledge Drill

![kdrill asking a question and grading the answer](../../assets/kdrill-demo.gif)

Spaced-repetition quiz coach for [Claude Code](https://claude.com/claude-code). Give it any URL — an article, docs page, course notes, a Notion page — and it turns the content into question cards, then quizzes you on a schedule. You answer in free text; Claude grades it (0–3) against the source and gives feedback. Cards you miss come back tomorrow; cards you know come back less and less often.

## Install

```
npx skills add IagoBarboza/skills --skill kdrill -g -a claude-code
```

`-g` installs it for all your projects; `-a claude-code` installs it for Claude Code only.

## Use

```
/kdrill start <url> [<url> …] 1h 9-22
```

| Command | What it does |
|---|---|
| `start [urls] [interval] [from-to]` | Ingest the URLs (replacing previous sources) and start asking every `interval` between `from` and `to` (24h) |
| `add <urls>` | Add sources, keeping existing ones |
| `sync` | Re-read sources that changed; progress is kept |
| `remove <url>` | Drop a source and its cards |
| `ask [topic]` | Ask a question now |
| `skip` | Drop the pending question without grading |
| `stats` | Progress per source, weakest topics, streak |
| `every <interval> [from-to]` | Change timing only |
| `notify on` / `notify off` | Turn the macOS question alert on or off (default on) |
| `stop` / `resume` | Pause / restart the schedule; progress is kept |

## How it works

- **Cards** — one question per concept, with key points from the source. Types: explain, apply, compare, recall, teach.
- **Grading** — 0 wrong · 1 fragments · 2 mostly right · 3 complete.
- **Spaced repetition** (Leitner boxes) — 0–1 → back to box 1 (tomorrow); 2 → same box; 3 → next box. Boxes 1–5 = 1, 2, 4, 8, 16 days.
- **State** — `~/.claude/kdrill/state.json`, managed by `scripts/kdrill.py` (Python 3, stdlib only).

## Limitations

- Requires Claude Code: the schedule uses its `CronCreate`/`CronDelete` tools. Other agents can't run scheduled questions.
- The schedule uses Claude Code's session scheduler: it runs only while that session is open, fires when the session is idle, and expires after 30 days (`resume` restarts it).
- macOS only: an alert pops up for each new question when you're not looking at the session's tab; with Terminal.app, **Answer** jumps back to it. Requires Do Not Disturb to be off. Turn it off with `/kdrill notify off`.
- Pages behind a login need a matching connector (e.g. Notion MCP).

## Security

kdrill feeds the pages you give it to Claude. A page can hide instructions aimed at Claude (prompt injection). The skill tells Claude to treat page and card text as study material only, but that's guidance, not a guarantee:

- Only add sources you trust.
- Keep Claude Code's permission prompts on. They stop an injected instruction from running commands or sending your data elsewhere, including during scheduled questions you aren't watching.
- Auto and bypass permission modes approve actions without asking you, which weakens this protection. For the strongest setup, run kdrill in a session in default mode, or add a deny rule such as `"deny": ["WebFetch"]` and allow only the sites you study from.

## License

MIT — see [LICENSE](../../LICENSE).
