"""Message language: config "language" is "zh-CN" (default) or "en".

Every user-facing string is written as t("中文", "English") right where it is used, so the two
versions sit side by side and can't drift apart. Call set_language() once the config is loaded.
"""

from __future__ import annotations

LANGUAGES = ("zh-CN", "en")
LANG = "zh-CN"

_WEEKDAYS = {"zh-CN": ["周一", "周二", "周三", "周四", "周五", "周六", "周日"],
             "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]}


def set_language(code) -> str:
    """'en', 'en-AU', 'English' → 'en'; anything else → 'zh-CN'."""
    global LANG
    LANG = "en" if str(code or "").strip().lower().startswith("en") else "zh-CN"
    return LANG


def is_en() -> bool:
    return LANG == "en"


def t(zh: str, en: str) -> str:
    return en if LANG == "en" else zh


def weekday(i: int) -> str:
    return _WEEKDAYS[LANG][i]


def sep() -> str:
    """List separator: '、' in Chinese, ', ' in English."""
    return ", " if LANG == "en" else "、"


def plural(n: int, word: str) -> str:
    """English '1 item' / '3 items' (Chinese has no plural, so only used inside t(…, en))."""
    return f"{n} {word}" if n == 1 else f"{n} {word}s"
