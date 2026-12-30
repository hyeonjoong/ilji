"""Hide secrets, and write punctuation with characters a keyboard has."""

from __future__ import annotations

import re

HIDDEN = "[hidden]"
START = r"(?<![A-Za-z0-9])"  # not \b, because a Korean word may stand right before a key
KEYS = re.compile(
    START + r"(?:sk-[\w-]{16,}|gh[pousr]_\w{16,}|github_pat_\w{16,}|glpat-[\w-]{16,}|hf_\w{16,}|npm_\w{16,}|pypi-[\w-]{16,}|(?:xox[a-z]|xapp)-[\w-]{10,}"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}|AIza[\w-]{30,}|GOCSPX-[\w-]{16,}|[sr]k_(?:live|test)_\w{10,}|eyJ[\w-]{10,}\.[\w-]{10,}(?:\.[\w-]*)?|hooks\.slack\.com/services/[\w/]{10,})"
)
BEARER = re.compile(START + r"(bearer|basic) ([\w.~+/=-]{12,})", re.I)
LOGIN = re.compile(r"://[^\s/:@]{0,100}:[^\s/@]{1,200}@")
NAMED = re.compile(
    r"((?:password|passwd|passphrase|secret|token|api[ _-]?key|access[ _-]?key|(?<![a-z])pwd?|비밀번호|비번|암호|토큰|패스워드)(?:\\?[\"'])?[ ]{0,3}(?:[:=\uff1a]|은|는|이|가|is)[ ]{0,3})"
    r"(\"[^\"\n]{0,500}\"|'[^'\n]{0,500}'|\S{4,})",
    re.I,
)
OPTION = re.compile(
    r"((?<![\w-])--[\w-]{0,40}(?:password|passwd|passphrase|secret|token|api-?key|access-?key)[ ]{1,3})"
    r"(\"[^\"\n]{1,500}\"|'[^'\n]{1,500}'|(?!(?:flag|option|argument|value|is|and|or)\b)[^\s\"'\uac00-\ud7a3-]\S{3,})",
    re.I,
)
BLOCK = "-----BEGIN "


def _named(m: re.Match) -> str:
    # After "is" an ordinary word may follow ("the token is missing"), after "=" or ":" and in quotes it is taken for a value.
    value = m[2]
    if value[0] in "\"'" and value[-1] == value[0]:
        return m[1] + value[0] + HIDDEN + value[0] if len(value) > 2 else m[0]
    if m[1].rstrip()[-1] not in ":=\uff1a" and not re.search(r"[\d!@#$%^&*]", value):
        return m[0]
    if m[1][:5].lower() == "token" or m[1][:2] == "토큰":
        if re.fullmatch(r"[\d,.]+(?:[만천백억개%]\S*|[km]\W*)", value, re.I):
            return m[0]  # a number of tokens
    return m[1] + HIDDEN + value[len(value.rstrip(",;)]}")) :]


def _bearer(m: re.Match) -> str:
    return f"{m[1]} {HIDDEN}" if re.search(r"[\d=+]|[a-z][A-Z]", m[2]) else m[0]  # not "basic understanding"


def mask(text: str) -> str:
    """Masking comes before any shortening, because half a key no longer looks like one."""
    at = text.find(BLOCK)
    while at >= 0:
        if "PRIVATE KEY" in text[at : at + 60]:
            end = text.find("-----END ", at)
            stop = text.find("-----", end + 9) if end >= 0 else -1
            text = text[:at] + HIDDEN + (text[stop + 5 :] if stop >= 0 else "")
        at = text.find(BLOCK, at + 1)
    text = KEYS.sub(HIDDEN, text)
    text = BEARER.sub(_bearer, text)
    text = LOGIN.sub(f"://{HIDDEN}@", text)
    text = OPTION.sub(lambda m: m[1] + (m[2][0] + HIDDEN + m[2][0] if m[2][0] in "\"'" else HIDDEN), text)
    return NAMED.sub(_named, text)


PLAIN = {
    0x2026: "...", 0x2212: "-", 0x2190: "<-", 0x2192: "->", 0x2194: "<->", 0x21D2: "=>", 0x00A7: "section ", 0x3001: ", ", 0x3002: ".",
    **dict.fromkeys((0x2018, 0x2019, 0x201A, 0x201B, 0x2032, 0x2035, 0x00B4, 0x300C, 0x300D), "'"),
    **dict.fromkeys((0x201C, 0x201D, 0x201E, 0x201F, 0x2033, 0x00AB, 0x00BB, 0x300E, 0x300F), '"'),
    **dict.fromkeys((*range(0x2010, 0x2016), 0x2022, 0x2023, 0x2043), "-"),
    **dict.fromkeys((0x00B7, 0x30FB, 0x318D, 0x2027, 0x2219, 0x22C5, 0xFF65), ", "),
    **dict.fromkeys((0x00A0, *range(0x2000, 0x200B), 0x202F, 0x3000), " "),
    **{0x2460 + n: f"({n + 1})" for n in range(20)},
    **{c: chr(c - 0xFEE0) for c in range(0xFF01, 0xFF5F)},
}  # fmt: skip
PICTURE = re.compile("[\u2190-\u21ff\u2300-\u23ff\u2460-\u24ff\u2500-\u27bf\u27f0-\u27ff\u2900-\u297f\u2b00-\u2bff\U0001f000-\U0001faff]")
# Terminal commands, control characters and marks that take no room.
UNSEEN = re.compile("\x1b\\[[0-9;?]*[A-Za-z]|[\x00-\x08\x0b-\x1f\x7f-\x9f\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u206f\u20e3\ufe00-\ufe0f\ufeff\U000e0000-\U000e007f]")


def plain(text: str) -> str:
    return PICTURE.sub("", UNSEEN.sub("", text.replace("\r\n", "\n").replace("\r", "\n")).translate(PLAIN))


def short(text: str, limit: int) -> str:
    """The beginning of a message on one line."""
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."
