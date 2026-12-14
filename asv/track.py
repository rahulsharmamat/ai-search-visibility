"""Track how often AI assistants mention your brand, and where, against competitors."""

import json
import re
import tomllib
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

URL_RE = re.compile(r"https?://[^\s)\]>\"']+")
# shortcut: bare (unlinked) domains only count for these TLDs, so "Node.js" is not a domain; extend as needed.
BARE_TLDS = "com|io|ai|co|in|org|net|app|dev|so|xyz|me|us|uk|de|fr|au|ca|tech|tools|info|biz"
BARE_DOMAIN_RE = re.compile(rf"(?<![\w@/.-])((?:[a-z0-9-]+\.)+(?:{BARE_TLDS}))(?![\w-])", re.I)


def load_config(path):
    with open(path, "rb") as fh:
        config = tomllib.load(fh)
    for key in ("brand", "prompts"):
        if not config.get(key):
            raise ValueError(f"{path}: '{key}' is required")
    entities = [_entity(config["brand"], config.get("aliases", []), config.get("domain"), is_brand=True)]
    for comp in config.get("competitors", []):
        entities.append(_entity(comp["name"], comp.get("aliases", []), comp.get("domain")))
    return {"entities": entities, "prompts": list(config["prompts"]), "system": config.get("system", "")}


def _entity(name, aliases, domain, is_brand=False):
    names = [name, *aliases] + ([domain] if domain else [])
    pattern = "|".join(re.escape(n) for n in sorted(set(names), key=len, reverse=True))
    return {"name": name, "domain": (domain or "").lower(), "is_brand": is_brand,
            "regex": re.compile(rf"(?<![\w-])(?:{pattern})(?![\w-])", re.I)}


def cited_domains(answer):
    """Domains the answer links to or names, normalised without 'www.'."""
    found = {urlparse(url).netloc.lower() for url in URL_RE.findall(answer)}
    found |= {d.lower() for d in BARE_DOMAIN_RE.findall(URL_RE.sub(" ", answer))}
    return {d.removeprefix("www.") for d in found if d}


def analyse_answer(answer, entities):
    """Which entities an answer mentions, in what order, and which domains it cites."""
    positions = {}
    for entity in entities:
        match = entity["regex"].search(answer)
        if match:
            positions[entity["name"]] = match.start()
    ranked = sorted(positions, key=positions.get)
    return {"mentions": {name: ranked.index(name) + 1 for name in ranked}, "domains": sorted(cited_domains(answer))}


def summarise(answers_by_prompt, entities):
    """answers_by_prompt: {prompt: [answer, ...]}. Returns per-entity and per-prompt metrics."""
    total = sum(len(a) for a in answers_by_prompt.values())
    if total == 0:
        raise ValueError("no answers to analyse")
    counts, rank_sums, cites, domains = Counter(), Counter(), Counter(), Counter()
    per_prompt = []
    for prompt, answers in answers_by_prompt.items():
        hits = Counter()
        for answer in answers:
            result = analyse_answer(answer, entities)
            for name, rank in result["mentions"].items():
                counts[name] += 1
                rank_sums[name] += rank
                hits[name] += 1
            domains.update(result["domains"])
            for entity in entities:
                if entity["domain"] and any(_same_site(d, entity["domain"]) for d in result["domains"]):
                    cites[entity["name"]] += 1
        per_prompt.append({"prompt": prompt, "answers": len(answers),
                           "mentioned": {e["name"]: hits[e["name"]] for e in entities}})
    all_mentions = sum(counts.values())
    rows = []
    for entity in entities:
        name = entity["name"]
        rows.append({
            "name": name,
            "is_brand": entity["is_brand"],
            "mention_rate": round(counts[name] / total, 3),
            "avg_rank": round(rank_sums[name] / counts[name], 2) if counts[name] else None,
            "share_of_voice": round(counts[name] / all_mentions, 3) if all_mentions else 0.0,
            "cited_rate": round(cites[name] / total, 3) if entity["domain"] else None,
        })
    rows.sort(key=lambda r: (-r["mention_rate"], r["avg_rank"] or 99))
    return {"answers": total, "entities": rows, "prompts": per_prompt,
            "top_domains": domains.most_common(10)}


def _same_site(found, domain):
    return found == domain or found.endswith("." + domain)


def compare(current, baseline):
    """Mention-rate change per entity since a previous JSON report."""
    before = {row["name"]: row["mention_rate"] for row in baseline["entities"]}
    return {row["name"]: round(row["mention_rate"] - before[row["name"]], 3)
            for row in current["entities"] if row["name"] in before}


def _pct(value):
    return "n/a" if value is None else f"{value * 100:.0f}%"


def to_markdown(report, provider, deltas=None):
    lines = [f"# AI answer visibility ({provider}, {report['answers']} answers)", "",
             "| Brand | Mentioned in | Avg position | Share of voice | Domain cited in |" + (" Change |" if deltas else ""),
             "|---|---|---|---|---|" + ("---|" if deltas else "")]
    for row in report["entities"]:
        name = f"**{row['name']}** (you)" if row["is_brand"] else row["name"]
        rank = "-" if row["avg_rank"] is None else f"#{row['avg_rank']:g}"
        line = f"| {name} | {_pct(row['mention_rate'])} | {rank} | {_pct(row['share_of_voice'])} | {_pct(row['cited_rate'])} |"
        if deltas:
            delta = deltas.get(row["name"])
            line += " new |" if delta is None else f" {delta * 100:+.0f} pts |"
        lines.append(line)
    brand = next(e["name"] for e in report["entities"] if e["is_brand"])
    missed = [p["prompt"] for p in report["prompts"] if p["mentioned"][brand] == 0]
    if missed:
        lines += ["", f"## Prompts where {brand} never came up", ""] + [f"- {p}" for p in missed]
    if report["top_domains"]:
        lines += ["", "## Most-cited domains", ""] + [f"- {d} ({n})" for d, n in report["top_domains"]]
    return "\n".join(lines) + "\n"


# --- providers -----------------------------------------------------------------

def replay_answers(path, prompts):
    """Load recorded answers: {prompt: [answer, ...]}. Missing prompts are an error, not a zero."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    missing = [p for p in prompts if p not in data]
    if missing:
        raise KeyError(f"{path} has no recorded answers for: {missing[0]!r} (+{len(missing) - 1} more)")
    return {p: list(data[p]) for p in prompts}


def live_answers(prompts, model, runs, system=""):  # pragma: no cover - needs a network and a key
    """Ask Claude each prompt `runs` times. Needs `pip install anthropic` and ANTHROPIC_API_KEY."""
    import anthropic

    client = anthropic.Anthropic()
    out = {}
    for prompt in prompts:
        out[prompt] = []
        for _ in range(runs):
            kwargs = {"system": system} if system else {}
            message = client.messages.create(model=model, max_tokens=1024,
                                             messages=[{"role": "user", "content": prompt}], **kwargs)
            out[prompt].append("".join(block.text for block in message.content if block.type == "text"))
    return out
