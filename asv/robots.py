"""A small robots.txt evaluator that follows RFC 9309.

Python's urllib.robotparser matches user agents by substring and takes the first
group that matches, so a "User-agent: Applebot" group wrongly decides for
Applebot-Extended. AI crawler tokens overlap like that a lot, hence this file.
"""

import re


def parse(text):
    """Return {lowercase token: [(allow: bool, pattern), ...]}.

    Consecutive User-agent lines share one group; groups for the same token merge.
    """
    groups = {}
    agents, in_rules = [], False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = (part.strip() for part in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            if in_rules:
                agents, in_rules = [], False
            agents.append(value.lower())
            groups.setdefault(value.lower(), [])
        elif key in ("allow", "disallow") and agents:
            in_rules = True
            if value:  # an empty Disallow allows everything: no rule needed
                for agent in agents:
                    groups[agent].append((key == "allow", value))
    return groups


def _matches(pattern, path):
    regex = "".join(".*" if c == "*" else re.escape(c) for c in pattern.rstrip("$"))
    if pattern.endswith("$"):
        regex += r"\Z"
    return re.match(regex, path) is not None


def can_fetch(groups, token, path="/"):
    """True if `token` may fetch `path`. Longest matching rule wins; Allow wins ties."""
    rules = groups.get(token.lower())
    if rules is None:
        rules = groups.get("*", [])
    best = None  # (length, allow)
    for allow, pattern in rules:
        if _matches(pattern, path):
            candidate = (len(pattern), allow)
            if best is None or candidate > best:
                best = candidate
    return True if best is None else best[1]


def has_group(groups, token):
    return token.lower() in groups
