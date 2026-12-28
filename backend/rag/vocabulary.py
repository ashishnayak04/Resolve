"""Conservative, reviewable vocabulary shared by indexing, retrieval and fingerprints."""
import re

_GROUPS = {
    "timeout": ("timed out", "times out", "timing out", "time out", "deadline exceeded"),
    "login": ("sign in", "log in", "sign-in", "log-in", "signin", "logon"),
    "unreachable": ("cannot reach", "can't reach", "unavailable", "not reachable"),
    "disconnect": ("disconnected", "disconnecting", "loses connection", "drops connection"),
    "deploy": ("deployed", "deployment", "rollout", "rolled out"),
    "postgresql": ("postgres", "pgsql"),
    "database": ("db",),
    "authentication": ("auth",),
    "denied": ("forbidden", "not permitted"),
    "exhausted": ("exhaustion", "depleted", "used up"),
    "restart": ("restarted", "reboot", "rebooted"),
    "certificate": ("cert",),
    "email": ("e-mail",),
    "expired": ("expiry", "expiration"),
}
_ALIASES = {term: canonical for canonical, terms in _GROUPS.items() for term in terms}
_PATTERN = re.compile(r"(?<![\w.-])(?:" + "|".join(map(re.escape, sorted(_ALIASES, key=len, reverse=True))) + r")(?![\w-])", re.I)


def normalize(value: str) -> str:
    return _PATTERN.sub(lambda match: _ALIASES[match[0].lower()], value)
