import json
import unittest

from asv import audit

BLOCK_TRAINING = """User-agent: GPTBot
User-agent: ClaudeBot
User-agent: Google-Extended
User-agent: CCBot
Disallow: /

User-agent: *
Allow: /
"""

PAGE = """<html><head><title>Acme Invoicing</title>
<script type="application/ld+json">{"@context": "https://schema.org", "@graph": [
  {"@type": "Organization", "name": "Acme"}, {"@type": ["SoftwareApplication", "Product"]}]}</script>
<script>var hidden = "this text is code, not content";</script>
</head><body><h1>Invoices that get paid</h1><p>%s</p></body></html>""" % ("GST-ready invoices. " * 40)


def fake_fetcher(responses):
    return lambda url: responses.get(url, (404, ""))


class CrawlerTest(unittest.TestCase):
    def test_blocking_training_only_is_reported_as_valid_choice(self):
        rows = audit.check_crawlers(200, BLOCK_TRAINING)
        blocked = {r["token"] for r in rows if r["allowed"] is False}
        self.assertEqual(blocked, {"GPTBot", "ClaudeBot", "Google-Extended", "CCBot"})
        result = {"crawlers": rows, "page": {"issues": []}, "llms_txt": {"issues": []}}
        self.assertTrue(audit.verdicts(result)[0].startswith("OK: training crawlers are blocked"))

    def test_blocked_search_crawler_is_a_fix(self):
        rows = audit.check_crawlers(200, "User-agent: OAI-SearchBot\nDisallow: /\n")
        result = {"crawlers": rows, "page": {"issues": []}, "llms_txt": {"issues": []}}
        self.assertTrue(audit.verdicts(result)[0].startswith("FIX: AI search crawlers are blocked (OAI-SearchBot)"))

    def test_missing_robots_allows_all_and_server_error_is_unknown(self):
        self.assertTrue(all(r["allowed"] for r in audit.check_crawlers(404, "")))
        self.assertTrue(all(r["allowed"] for r in audit.check_crawlers(403, "")))
        self.assertTrue(all(r["allowed"] is None for r in audit.check_crawlers(503, "")))


class PageTest(unittest.TestCase):
    def test_reads_jsonld_types_and_ignores_script_text(self):
        page = audit.check_page(200, PAGE)
        self.assertEqual(page["schema_types"], ["Organization", "Product", "SoftwareApplication"])
        self.assertEqual(page["title"], "Acme Invoicing")
        self.assertEqual(page["issues"], [])

    def test_javascript_only_page_is_flagged(self):
        page = audit.check_page(200, '<html><body><div id="root"></div><script src="app.js"></script></body></html>')
        self.assertTrue(any("JavaScript" in issue for issue in page["issues"]))
        self.assertTrue(any("JSON-LD" in issue for issue in page["issues"]))

    def test_broken_jsonld_is_flagged(self):
        page = audit.check_page(200, '<script type="application/ld+json">{"@type": "Org",}</script>')
        self.assertTrue(any("not valid JSON" in issue for issue in page["issues"]))


class LlmsTxtTest(unittest.TestCase):
    def test_good_file(self):
        text = "# Acme\n\n> Invoicing for freelancers.\n\n- [Pricing](https://acme.example/pricing): plans\n"
        self.assertEqual(audit.check_llms_txt(200, text), {"present": True, "links": 1, "issues": []})

    def test_file_without_title_or_links(self):
        result = audit.check_llms_txt(200, "Acme does invoices.\n")
        self.assertEqual(len(result["issues"]), 3)

    def test_missing(self):
        self.assertFalse(audit.check_llms_txt(404, "")["present"])


class EndToEndTest(unittest.TestCase):
    def test_audit_uses_site_root_and_page_path(self):
        fetcher = fake_fetcher({
            "https://acme.example/robots.txt": (200, "User-agent: *\nDisallow: /app/\n"),
            "https://acme.example/pricing": (200, PAGE),
        })
        result = audit.audit("acme.example/pricing", fetcher=fetcher)
        self.assertTrue(all(r["allowed"] for r in result["crawlers"]))
        self.assertFalse(result["llms_txt"]["present"])
        report = audit.to_markdown(result)
        self.assertIn("| OAI-SearchBot | OpenAI | AI search indexing | allowed |", report)
        json.dumps(result)  # the --json output must serialise


if __name__ == "__main__":
    unittest.main()
