"""Keep secrets out of logs, and out of every prompt.

When a model call fails, the useful thing to log is why -- "authentication
failed", "model not found" -- and the provider's own message usually says.
But those messages sometimes echo part of the key back, and CI logs on a
public repository are public. So the message is cut to its first line, cut
to a readable length, and anything key-shaped is replaced before it is
written anywhere.

Code is different from an error message: long names and hashes are normal in it,
so `mask_secrets` matches known key formats and values assigned to names like
`password` or `api_key`. It is pattern-based and can miss a secret that looks
like neither. It never changes the number of lines, so line numbers in a
review still point at the right place.
"""

from __future__ import annotations

import re

# Deliberately broad: a false positive costs one redacted word in a log
# line; a false negative costs a key.
_KEY_LIKE = re.compile(
    r"(sk-[A-Za-z0-9_-]{8,}|nvapi-[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9]{8,}"
    r"|AKIA[0-9A-Z]{12,}|Bearer\s+\S+|[A-Za-z0-9_-]{32,})"
)
_MAX_LEN = 240

MASK = "[redacted]"

# Formats that identify themselves, whatever they are assigned to.
_KNOWN_SECRET = re.compile(
    r"\bsk-[A-Za-z0-9_-]{16,}|\b[srp]k_(?:live|test)_[A-Za-z0-9]{10,}|\bwhsec_[A-Za-z0-9]{16,}"
    r"|\bnvapi-[A-Za-z0-9_-]{16,}|\bgsk_[A-Za-z0-9]{20,}|\bhf_[A-Za-z0-9]{20,}"
    r"|\bgh[pousr]_[A-Za-z0-9]{16,}|\bgithub_pat_[A-Za-z0-9_]{20,}|\bglpat-[A-Za-z0-9_-]{16,}"
    r"|\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|\bAIza[A-Za-z0-9_-]{30,}|\bxox[abeprs]-[A-Za-z0-9-]{10,}"
    r"|\bnpm_[A-Za-z0-9]{30,}|\bpypi-[A-Za-z0-9_-]{30,}|\bSG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}"
    r"|\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"
)
_PRIVATE_KEY = re.compile(
    r"(-----BEGIN [A-Z ]*PRIVATE KEY-----)"
    r"((?:\\[nr]|[A-Za-z0-9+/=]|\r?\n[ +-]?[ \t]*[\"']?(?=[A-Za-z0-9+/=]{8}))+)"
)
_URL_PASSWORD = re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s:/@\"']*:)([^\s/@\"'${}<>\[\]]{3,})(?=@)", re.I)
_BEARER = re.compile(r"(\bBearer\s+)([A-Za-z0-9._~+/=-]{16,})")

_SECRET_NAME = (
    r"[\w-]{0,40}(?:password|passwd|secret|api[_-]?key|access[_-]?key|private[_-]?key|token|credential)[\w-]{0,40}"
)
# `api_key: str = "..."`, `"password": "..."`, `client_secret='...'`
_QUOTED_VALUE = re.compile(
    rf"(\b{_SECRET_NAME}[\"']?\s*(?::\s*[\w\[\]| .]{{1,40}}?)?\s*(?::=|=>|[:=])\s*[rbu]?)"
    r"(\"[^\"\s]{8,}\"|'[^'\s]{8,}')",
    re.I,
)
# `API_KEY=...` in an env file or shell script, with an optional diff marker
_ENV_VALUE = re.compile(
    rf"(^[ +-]?[ \t]*(?:export[ \t]+)?{_SECRET_NAME}=)([A-Za-z0-9+/=_.~@%!#^&*-]{{8,}})(?=[ \t]*\r?$)",
    re.I | re.M,
)


def _looks_random(value: str) -> bool:
    """Letters and digits together. Skips names, words and `${PLACEHOLDERS}`."""
    return (
        any(c.isdigit() for c in value)
        and any(c.isalpha() for c in value)
        and not re.search(r"[$<{(\[]", value)
    )


def mask_secrets(text: str) -> str:
    """`text` with recognizable secret values replaced by `[redacted]`."""

    def private_key(match: re.Match[str]) -> str:
        return match[1] + re.sub(r"[A-Za-z0-9+/=]{8,}", MASK, match[2])

    def quoted(match: re.Match[str]) -> str:
        value = match[2]
        return f"{match[1]}{value[0]}{MASK}{value[0]}" if _looks_random(value[1:-1]) else match[0]

    def env(match: re.Match[str]) -> str:
        return match[1] + MASK if _looks_random(match[2]) else match[0]

    text = _PRIVATE_KEY.sub(private_key, text)
    text = _KNOWN_SECRET.sub(MASK, text)
    text = _URL_PASSWORD.sub(rf"\1{MASK}", text)
    text = _BEARER.sub(rf"\1{MASK}", text)
    text = _QUOTED_VALUE.sub(quoted, text)
    return _ENV_VALUE.sub(env, text)


def redact(text: str) -> str:
    return _KEY_LIKE.sub("[redacted]", text)


def describe_error(exc: BaseException) -> str:
    """`AuthenticationError: the api key is invalid` -- class name, then the
    first line of the message, redacted and trimmed."""
    lines = str(exc).strip().splitlines()
    first = next((line.strip() for line in lines if line.strip()), "")
    text = f"{type(exc).__name__}: {first}" if first else type(exc).__name__
    text = redact(text)
    return text if len(text) <= _MAX_LEN else text[: _MAX_LEN - 3] + "..."
