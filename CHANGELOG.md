# Changelog

All notable changes to this project are listed here. Versions follow [Semantic Versioning](https://semver.org/).

## [1.0.0] — 2026-11-30

First public release.

### Added
- **Pushes to Telegram**: new Ed threads, announcements and lessons; Moodle tasks, deadline reminders
  (with the real submission status), announcements, grades, materials, recordings and files.
- **Grades**: per-unit marks from weighted Moodle items, what you need to pass, a first-year WAM estimate.
- **OnTrack**: status changes, tutor comments, target-date reminders; login renews itself from a saved Okta session.
- **Exams**: the student-portal exam timetable, changes, reminders and a countdown.
- **Attendance-code reminders**: codes posted by staff on Ed and Moodle (text or images via OCR). Reminder only:
  nothing ever reads or submits to an attendance site.
- **Commands**: `/today`, `/week`, `/due`, `/code`, `/grades`, `/exams`, `/ontrack`, `/remind`, `/okta`, `/status`, `/help`.
- **Daily and weekly briefings**, an optional iCalendar feed, server-health alerts.
- **Languages**: every message in English or Simplified Chinese (`"language"` in the config).
- **Optional login renewal** (macOS + Chrome): extension → local agent → SSH forced command on the server,
  in English and Simplified Chinese.
- systemd units, setup scripts, CI on Python 3.11–3.13, 105 tests.

### Security
- Read-only by design: mutating CLI verbs are refused, OnTrack and the portal are read through fixed GET paths.
- The bot only sends to and answers one private chat (chat id, sender id, optional username lock).
- The Moodle session cookie is never sent to another host, including across redirects.

[1.0.0]: https://github.com/Authority520/edmoodle-bot/releases/tag/v1.0.0
