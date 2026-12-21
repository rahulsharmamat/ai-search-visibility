"""Audit how ready a website is to be read and cited by AI assistants."""

import json
import re
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

from . import robots
from .crawlers import CRAWLERS, PURPOSE_LABEL, SEARCH, TRAINING, USER

USER_AGENT = "ai-search-visibility/0.2 (+https://github.com/rahulsharmamat/ai-search-visibility)"
THIN_TEXT_CHARS = 500  # below this, the page probably needs JavaScript to show its content


def fetch(url, timeout=15):
    """Return (status, text, X-Robots-Tag values). Status 0 means the request never got an answer."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            tags = response.headers.get_all("X-Robots-Tag") or []
            return response.status, response.read(2_000_000).decode("utf-8", "replace"), tags
    except urllib.error.HTTPError as err:
        return err.code, "", []
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        return 0, str(err), []


def check_crawlers(status, text, path="/"):
    """One row per AI crawler: may it fetch `path`, and why."""
    # RFC 9309 2.3.1: a 4xx means "no rules", so crawlers may fetch anything.
    # A 5xx or no answer means "unreachable", which crawlers treat as "keep out" for now.
    if 400 <= status < 500:
        return [_row(token, op, purpose, True, f"no robots.txt (HTTP {status})") for token, op, purpose in CRAWLERS]
    if status != 200:
        why = f"robots.txt unreachable (HTTP {status})" if status else "robots.txt unreachable (no response)"
        return [_row(token, op, purpose, None, why) for token, op, purpose in CRAWLERS]
    groups = robots.parse(text)
    rows = []
    for token, operator, purpose in CRAWLERS:
        allowed = robots.can_fetch(groups, token, path)
        rule = "named group" if robots.has_group(groups, token) else ("* group" if "*" in groups else "no rule")
        rows.append(_row(token, operator, purpose, allowed, rule))
    return rows


def _row(token, operator, purpose, allowed, source):
    return {"token": token, "operator": operator, "purpose": purpose, "allowed": allowed, "source": source}


def check_llms_txt(status, text):
    """Check /llms.txt against the llmstxt.org format: an H1 title, then Markdown links."""
    if status != 200 or not text.strip():
        return {"present": False, "issues": ["No /llms.txt (optional, but a cheap win for docs-heavy sites)."]}
    lines = [line for line in text.splitlines() if line.strip()]
    issues = []
    if not lines[0].startswith("# "):
        issues.append("First line should be an H1 title, for example '# Acme CRM'.")
    if not any(line.lstrip().startswith(">") for line in lines):
        issues.append("Add a one-line '> summary' under the title.")
    links = sum(line.count("](") for line in lines)
    if links == 0:
        issues.append("List your key pages as Markdown links: '- [Pricing](https://...): what it covers'.")
    return {"present": True, "links": links, "issues": issues}


# Robots meta names / X-Robots-Tag prefixes, and which AI answer engines read them.
AGENT_ENGINES = {"robots": ("Google", "Bing"), "googlebot": ("Google",), "bingbot": ("Bing",)}

# directive -> (level, engines it applies to, what it costs). Sources:
# Google: https://developers.google.com/search/docs/appearance/ai-features
#         https://developers.google.com/search/docs/crawling-indexing/robots-meta-tag
# Bing:   https://blogs.bing.com/webmaster/september-2023/Announcing-new-options-for-webmasters-to-control-usage-of-their-content-in-Bing-Chat
DIRECTIVES = {
    "noindex": ("FIX", ("Google", "Bing"), "the page is dropped from the index, so AI Overviews, AI Mode and Copilot cannot cite it"),
    "none": ("FIX", ("Google", "Bing"), "same as noindex + nofollow: the page cannot be cited in AI answers"),
    "nosnippet": ("CHECK", ("Google", "Bing"), "no text from the page may be quoted in results, and Google applies this to AI Overviews and AI Mode too"),
    "max-snippet:0": ("CHECK", ("Google", "Bing"), "same as nosnippet: no text may be quoted in AI answers"),
    "noarchive": ("CHECK", ("Bing",), "Bing leaves the page out of Copilot answers (Google ignores noarchive)"),
    "nocache": ("CHECK", ("Bing",), "Copilot may show only the URL, title and snippet, not the page's content"),
}


def parse_directives(content):
    """'noindex, max-snippet: 0' -> {'noindex', 'max-snippet:0'}."""
    return {re.sub(r"\s*:\s*", ":", part.strip().lower()) for part in content.split(",") if part.strip()}


def check_directives(meta, header_values):
    """Find robots meta tags and X-Robots-Tag headers that keep the page out of AI answers.

    meta: [(name, content)] from <meta name="robots|googlebot|bingbot">; header_values: raw X-Robots-Tag values.
    """
    sources = [(f'<meta name="{name}">', name, content) for name, content in meta]
    for value in header_values:
        # An optional "agent:" prefix scopes the header, e.g. "googlebot: noindex".
        agent, sep, rest = value.partition(":")
        scoped = sep and agent.strip().lower() in AGENT_ENGINES and agent.strip().lower() != "robots"
        sources.append(("X-Robots-Tag header", agent.strip().lower() if scoped else "robots", rest if scoped else value))
    findings = []
    for where, agent, content in sources:
        for directive in sorted(parse_directives(content) & DIRECTIVES.keys()):
            level, engines, cost = DIRECTIVES[directive]
            hit = [e for e in engines if e in AGENT_ENGINES.get(agent, ())]
            if hit:
                findings.append({"level": level, "directive": directive, "where": where, "engines": hit,
                                 "message": f"{where} says '{directive}' for {' and '.join(hit)}: {cost}."})
    return findings


class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.jsonld, self.text, self.title, self.robots_meta = [], [], "", []
        self._in = None  # "jsonld", "skip" or "title"

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and (attrs.get("name") or "").lower() in AGENT_ENGINES:
            self.robots_meta.append((attrs["name"].lower(), attrs.get("content") or ""))
        if tag == "script" and (attrs.get("type") or "").lower() == "application/ld+json":
            self._in, self._buffer = "jsonld", []
        elif tag in ("script", "style", "noscript", "template", "svg"):
            self._in = "skip"
        elif tag == "title" and self._in is None:
            self._in = "title"

    def handle_endtag(self, tag):
        if self._in == "jsonld" and tag == "script":
            self.jsonld.append("".join(self._buffer))
            self._in = None
        elif self._in == "skip" and tag in ("script", "style", "noscript", "template", "svg"):
            self._in = None
        elif self._in == "title" and tag == "title":
            self._in = None

    def handle_data(self, data):
        if self._in == "jsonld":
            self._buffer.append(data)
        elif self._in == "title":
            self.title += data.strip()
        elif self._in is None:
            self.text.append(data)


def _types(node):
    if isinstance(node, list):
        return [t for item in node for t in _types(item)]
    if not isinstance(node, dict):
        return []
    found = node.get("@type", [])
    found = [found] if isinstance(found, str) else list(found)
    return found + _types(node.get("@graph", []))


def check_page(status, html, robots_headers=()):
    """Structured data, robots directives, and whether the content is in the HTML AI crawlers actually see."""
    if status != 200:
        got = f"HTTP {status}" if status else "no response"
        return {"reachable": False, "issues": [
            f"Could not load the page ({got}). If a firewall or CDN bot filter blocked this script, "
            "it may block AI crawlers too, whatever robots.txt says. Check your CDN's bot settings."]}
    parser = _PageParser()
    parser.feed(html)
    types, issues = [], []
    for block in parser.jsonld:
        try:
            types += _types(json.loads(block))
        except json.JSONDecodeError:
            issues.append("A JSON-LD block is not valid JSON, so nothing reads it.")
    text_chars = len(" ".join(" ".join(parser.text).split()))
    if not types:
        issues.append("No schema.org JSON-LD. Add Organization (home page) and Article/Product/FAQPage where they fit.")
    if text_chars < THIN_TEXT_CHARS:
        issues.append(
            f"Only {text_chars} characters of text in the raw HTML. Many AI crawlers do not run JavaScript, "
            "so they may see an empty page. Server-render or pre-render your key pages."
        )
    return {"reachable": True, "title": parser.title, "schema_types": sorted(set(types)),
            "text_chars": text_chars, "directives": check_directives(parser.robots_meta, list(robots_headers)),
            "issues": issues}


def audit(url, fetcher=fetch):
    if "://" not in url:
        url = "https://" + url
    parts = urlparse(url)
    root = f"{parts.scheme}://{parts.netloc}"
    path = parts.path or "/"
    # A fetcher returns (status, text) or (status, text, X-Robots-Tag values).
    robots_status, robots_text, *_ = fetcher(urljoin(root, "/robots.txt"))
    llms_status, llms_text, *_ = fetcher(urljoin(root, "/llms.txt"))
    page_status, page_html, *page_headers = fetcher(url)
    return {
        "url": url,
        "crawlers": check_crawlers(robots_status, robots_text, path),
        "llms_txt": check_llms_txt(llms_status, llms_text),
        "page": check_page(page_status, page_html, page_headers[0] if page_headers else ()),
    }


def verdicts(result):
    """Plain-English takeaways, most important first."""
    out = []
    if any(r["allowed"] is None for r in result["crawlers"]):
        out.append("CHECK: " + result["crawlers"][0]["source"] + ". Crawlers treat an unreachable robots.txt "
                   "as 'keep out' until it comes back, so fix this first.")
    blocked = {p: [r["token"] for r in result["crawlers"] if r["purpose"] == p and r["allowed"] is False]
               for p in (SEARCH, USER, TRAINING)}
    directives = result["page"].get("directives", [])
    out += [f"{d['level']}: {d['message']}" for d in directives if d["level"] == "FIX"]
    if blocked[SEARCH]:
        out.append("FIX: AI search crawlers are blocked (" + ", ".join(blocked[SEARCH]) + "). "
                   "Those assistants cannot index this page, so they will not cite it.")
    if blocked[USER]:
        out.append("CHECK: user-triggered fetchers are blocked (" + ", ".join(blocked[USER]) + "). "
                   "When someone pastes your link into an assistant it may fail to read it.")
    if blocked[TRAINING] and not blocked[SEARCH] and not any(d["level"] == "FIX" for d in directives):
        out.append("OK: training crawlers are blocked but search crawlers are allowed. "
                   "That is a valid choice: you stay citable without feeding model training.")
    out += [f"{d['level']}: {d['message']}" for d in directives if d["level"] != "FIX"]
    if not any(blocked.values()) and not out:
        out.append("OK: every AI crawler on the list may fetch this page.")
    out += ["CHECK: " + issue for issue in result["page"]["issues"]]
    out += ["TIP: " + issue for issue in result["llms_txt"]["issues"]]
    return out


def to_markdown(result):
    lines = [f"# AI search readiness: {result['url']}", ""]
    lines += [f"- {v}" for v in verdicts(result)]
    lines += ["", "## AI crawlers (robots.txt)", "", "| Crawler | Operator | Purpose | Access | Decided by |",
              "|---|---|---|---|---|"]
    for row in result["crawlers"]:
        access = {True: "allowed", False: "**blocked**", None: "unknown"}[row["allowed"]]
        lines.append(f"| {row['token']} | {row['operator']} | {PURPOSE_LABEL[row['purpose']]} | {access} | {row['source']} |")
    page = result["page"]
    if page["reachable"]:
        lines += ["", "## Page", "", f"- Title: {page['title'] or '(none)'}",
                  f"- Schema.org types: {', '.join(page['schema_types']) or '(none)'}",
                  f"- Text in raw HTML: {page['text_chars']} characters",
                  f"- Robots directives that limit AI answers: "
                  f"{', '.join(sorted({d['directive'] for d in page['directives']})) or '(none)'}"]
    llms = result["llms_txt"]
    lines += ["", "## llms.txt", "", f"- Present: {'yes' if llms['present'] else 'no'}"]
    if llms["present"]:
        lines.append(f"- Links listed: {llms['links']}")
    return "\n".join(lines) + "\n"
