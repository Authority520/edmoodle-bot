"""Tag announcements by what they are about (exam / quiz / assignment / grades / materials / changes).

Tags are rendered as Telegram hashtags (#考试 / #exam …) so tapping one lists every past push with it.
Urgent kinds (exam, a changed deadline/venue, a cancelled class) get a 🚨 marker when the post
comes from staff, so they stand out from routine chatter.
"""

from __future__ import annotations

import re

from i18n import t

# (tag, urgent, pattern) — checked in order; at most MAX_TAGS tags per post
RULES: list[tuple[str, bool, re.Pattern]] = [
    ("取消", True, re.compile(r"\bcancel+ed\b|\bno (?:class|lecture|tutorial|workshop|lab|applied)s?\b(?! code)|取消|停课", re.I)),
    ("变更", True, re.compile(
        r"\b(?:extension|extended|postponed|rescheduled|brought forward|moved to)\b"
        r"|\bchange[sd]? (?:to|in|of)\b.{0,40}\b(?:due|deadline|date|time|venue|room|location|schedule)"
        r"|\b(?:due date|deadline|venue|room|location|time)s? (?:has|have)? ?(?:been )?(?:changed|updated|moved)"
        r"|延期|改到|调整到|更改|变更", re.I)),
    ("考试", True, re.compile(r"\b(?:final )?exams?\b|\bexamination|\bmid-?sem(?:ester)?\b|\bmid-?term\b|考试|期末|期中", re.I)),
    ("测验", False, re.compile(r"\bquiz(?:zes)?\b|测验|小测", re.I)),
    ("成绩", False, re.compile(r"\b(?:grades?|marks?|results?|feedback)\b.{0,30}\b(?:released|available|published|out|returned)\b"
                             r"|\b(?:released|published)\b.{0,30}\b(?:grades?|marks?|results?)\b|成绩|出分|分数", re.I)),
    ("作业", False, re.compile(r"\bassignments?\b|\bassessments?\b|\bAT ?\d\b|\bsubmission\b|\bportfolio\b|\bproject\b|作业|提交", re.I)),
    ("资料", False, re.compile(r"\bslides?\b|\blecture notes?\b|\brecordings?\b|\bmaterials?\b|\bsolutions?\b|\bworksheets?\b|资料|课件|讲义|录播", re.I)),
]
MAX_TAGS = 2
EN_TAGS = {"取消": "cancelled", "变更": "change", "考试": "exam", "测验": "quiz", "成绩": "grades",
           "作业": "assignment", "资料": "materials"}


def tags(title: str, body: str = "") -> list[tuple[str, bool]]:
    """[(tag, urgent)] for a post; the title counts fully, only the start of the body is read."""
    text = f"{title or ''}\n{(body or '')[:1500]}"
    out: list[tuple[str, bool]] = []
    for tag, urgent, rx in RULES:
        if rx.search(text):
            out.append((tag, urgent))
        if len(out) >= MAX_TAGS:
            break
    return out


def badge(title: str, body: str = "", staff: bool = True) -> tuple[str, str]:
    """(prefix, hashtags) — prefix is '🚨 ' for urgent staff posts, hashtags like ' #考试 #变更'."""
    found = tags(title, body)
    if not found:
        return "", ""
    urgent = staff and any(u for _, u in found)
    return ("🚨 " if urgent else ""), " " + " ".join(f"#{t(tag, EN_TAGS[tag])}" for tag, _ in found)
