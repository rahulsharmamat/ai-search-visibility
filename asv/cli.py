"""Command line: `asv audit <url>` and `asv track <config.toml>`."""

import argparse
import json
import sys
from pathlib import Path

from . import audit, track

DEFAULT_MODEL = "claude-sonnet-5-5"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="asv", description="AI search visibility for marketers.")
    sub = parser.add_subparsers(dest="command", required=True)

    a = sub.add_parser("audit", help="check whether AI crawlers can read and cite a page")
    a.add_argument("url")
    a.add_argument("--json", action="store_true", help="print JSON instead of Markdown")

    t = sub.add_parser("track", help="measure how often AI answers mention you vs competitors")
    t.add_argument("config", help="TOML file with brand, competitors and prompts")
    t.add_argument("--replay", metavar="FILE", help="use recorded answers instead of calling a model")
    t.add_argument("--model", default=DEFAULT_MODEL, help=f"Claude model for live runs (default {DEFAULT_MODEL})")
    t.add_argument("--runs", type=int, default=3, help="answers per prompt in live runs (answers vary)")
    t.add_argument("--record", metavar="FILE", help="save live answers here so the run can be replayed")
    t.add_argument("--baseline", metavar="FILE", help="earlier --json report to show week-on-week change")
    t.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    args = parser.parse_args(argv)

    if args.command == "audit":
        result = audit.audit(args.url)
        print(json.dumps(result, indent=2) if args.json else audit.to_markdown(result), end="" if not args.json else "\n")
        return 1 if any(v.startswith("FIX") for v in audit.verdicts(result)) else 0

    config = track.load_config(args.config)
    if args.replay:
        answers, provider = track.replay_answers(args.replay, config["prompts"]), f"replay of {Path(args.replay).name}"
    else:
        answers, provider = track.live_answers(config["prompts"], args.model, args.runs, config["system"]), args.model
        if args.record:
            Path(args.record).write_text(json.dumps(answers, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    report = track.summarise(answers, config["entities"])
    if args.json:
        print(json.dumps({"provider": provider, **report}, indent=2))
        return 0
    deltas = None
    if args.baseline:
        deltas = track.compare(report, json.loads(Path(args.baseline).read_text(encoding="utf-8")))
    print(track.to_markdown(report, provider, deltas), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
