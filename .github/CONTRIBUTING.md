# Contributing

Thanks for helping! Issues and pull requests are welcome in English or Chinese（中文也可以）.

## Ground rules

- **Read-only.** The bot must never post, submit or change anything on Ed, Moodle, OnTrack, the student
  portal or any attendance system. Pull requests that add write actions will not be merged.
- **No real data.** Never paste tokens, cookies, chat ids, student ids, real unit enrolments, grades or
  attendance codes into issues, commits or tests. Use made-up values such as `ABC1001` and `D4KP8`.
- **Standard library only** for the Python code under `src/` (optional extras such as Pillow must stay optional).

## Development

```bash
git clone https://github.com/Authority520/edmoodle-bot
cd edmoodle-bot
python3 -m unittest discover -s tests
```

The tests fake every CLI call and HTTP request, so they need no network or accounts. CI runs them on
Python 3.11, 3.12 and 3.13.

- Python code lives in `src/`, one module per source (`ontrack.py`, `portal.py`, `codes.py`, …);
  `monitor.py` runs the checks and `bot.py` answers commands.
- Add or update a test in `tests/` for every behaviour change.
- Every Telegram message exists in both languages: write it as `t("中文", "English")` (from `src/i18n.py`, imported
  as `tr` in the larger modules) and extend `tests/test_i18n.py`, which fails if Chinese leaks into English output.
- If you change a script path, update `deploy/systemd/`, both READMEs and `renew/install-mac.sh`.

## Pull requests

Keep them focused, describe what changed and how you tested it, and make sure `python3 -m unittest
discover -s tests` passes.
