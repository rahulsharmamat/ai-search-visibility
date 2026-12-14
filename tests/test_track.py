import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from asv import cli, track

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def entities():
    return [track._entity("Acme Invoicing", ["Acme"], "acme.example", is_brand=True),
            track._entity("Globex Billing", ["Globex"], "globex.example")]


class AnswerTest(unittest.TestCase):
    def test_rank_follows_first_mention(self):
        result = track.analyse_answer("Try Globex first. Acme is cheaper. Globex again.", entities())
        self.assertEqual(result["mentions"], {"Globex Billing": 1, "Acme Invoicing": 2})

    def test_alias_needs_word_boundaries(self):
        self.assertEqual(track.analyse_answer("Acmeworks and Globexia", entities())["mentions"], {})
        self.assertIn("Acme Invoicing", track.analyse_answer("see www.acme.example.", entities())["mentions"])

    def test_cited_domains(self):
        answer = "Docs at https://www.globex.example/docs, pricing on acme.io. Built with Node.js."
        self.assertEqual(track.cited_domains(answer), {"globex.example", "acme.io"})


class SummaryTest(unittest.TestCase):
    def test_metrics(self):
        answers = {"q1": ["Acme then Globex https://acme.example", "Globex only"], "q2": ["Neither"]}
        report = track.summarise(answers, entities())
        rows = {r["name"]: r for r in report["entities"]}
        self.assertEqual(report["answers"], 3)
        self.assertEqual(rows["Globex Billing"]["mention_rate"], 0.667)
        self.assertEqual(rows["Globex Billing"]["avg_rank"], 1.5)
        self.assertEqual(rows["Acme Invoicing"]["share_of_voice"], 0.333)
        self.assertEqual(rows["Acme Invoicing"]["cited_rate"], 0.333)
        self.assertEqual(report["entities"][0]["name"], "Globex Billing")
        self.assertIn("- q2", track.to_markdown(report, "test"))

    def test_no_answers_is_an_error(self):
        with self.assertRaises(ValueError):
            track.summarise({}, entities())

    def test_replay_refuses_missing_prompts(self):
        with self.assertRaises(KeyError):
            track.replay_answers(EXAMPLES / "recordings" / "invoicing-week1.json", ["not recorded"])


class ExampleTest(unittest.TestCase):
    """The README example must keep working."""

    def test_week_on_week(self):
        config = track.load_config(EXAMPLES / "invoicing.toml")
        weeks = [track.summarise(track.replay_answers(EXAMPLES / "recordings" / f"invoicing-week{n}.json",
                                                      config["prompts"]), config["entities"]) for n in (1, 2)]
        self.assertEqual(track.compare(weeks[1], weeks[0])["Acme Invoicing"], 0.167)

    def test_cli_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "week1.json"
            config = str(EXAMPLES / "invoicing.toml")
            rec = EXAMPLES / "recordings"
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cli.main(["track", config, "--replay", str(rec / "invoicing-week1.json"), "--json"])
            baseline.write_text(out.getvalue())
            self.assertEqual(json.loads(baseline.read_text())["answers"], 6)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cli.main(["track", config, "--replay", str(rec / "invoicing-week2.json"), "--baseline", str(baseline)])
            self.assertIn("| **Acme Invoicing** (you) | 67% | #1.5 | 33% | 17% | +17 pts |", out.getvalue())

    def test_config_requires_prompts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.toml"
            path.write_text('brand = "Acme"\n')
            with self.assertRaises(ValueError):
                track.load_config(path)


if __name__ == "__main__":
    unittest.main()
