# ai-search-visibility

[![tests](https://github.com/rahulsharmamat/ai-search-visibility/actions/workflows/tests.yml/badge.svg)](https://github.com/rahulsharmamat/ai-search-visibility/actions/workflows/tests.yml)

Buyers now ask ChatGPT, Claude and Perplexity *"what's the best tool for X?"* before they ever reach Google. This is a small command-line tool that answers the two questions a marketer should ask about that:

1. **Can AI assistants even read my site?** `asv audit` checks robots.txt against 21 AI crawlers, catches `noindex`/`nosnippet` tags and headers that keep a page out of AI answers, looks for schema.org data and `llms.txt`, and warns when your page is empty without JavaScript.
2. **When buyers ask, do I come up?** `asv track` puts your buyers' real questions to an AI model, then measures how often you're mentioned, in what position, how often your site is cited, and your share of voice against competitors, week on week.

Python 3.11+, no dependencies for the audit. Built by [Rahul Sharma](https://github.com/rahulsharmamat), a marketer who builds with Claude.

## Install

```bash
git clone https://github.com/rahulsharmamat/ai-search-visibility.git
cd ai-search-visibility
pip install .            # or just run `python -m asv` from the folder
pip install ".[live]"    # only if you want `asv track` to call Claude
```

## 1. Audit a page

```bash
asv audit https://yoursite.com/pricing
```

```
# AI search readiness: https://yoursite.com/pricing

- FIX: AI search crawlers are blocked (OAI-SearchBot). Those assistants cannot index this page, so they will not cite it.
- CHECK: No schema.org JSON-LD. Add Organization (home page) and Article/Product/FAQPage where they fit.
- CHECK: Only 0 characters of text in the raw HTML. Many AI crawlers do not run JavaScript, so they may see an empty page. Server-render or pre-render your key pages.
- TIP: No /llms.txt (optional, but a cheap win for docs-heavy sites).

## AI crawlers (robots.txt)

| Crawler | Operator | Purpose | Access | Decided by |
|---|---|---|---|---|
| OAI-SearchBot | OpenAI | AI search indexing | **blocked** | named group |
| Claude-SearchBot | Anthropic | AI search indexing | allowed | * group |
...
```

The crawlers are grouped by what blocking them costs you:

| Purpose | Example tokens | If you block it |
|---|---|---|
| AI search indexing | OAI-SearchBot, Claude-SearchBot, PerplexityBot | That assistant can't cite you. Almost always a mistake. |
| User-triggered fetch | ChatGPT-User, Claude-User, Perplexity-User | Pasting your link into an assistant may fail. |
| Model training | GPTBot, ClaudeBot, Google-Extended, CCBot | You opt out of training data. A fair choice, and you stay citable. |

robots.txt only decides whether a crawler may *fetch* the page. Robots meta tags and `X-Robots-Tag` headers decide whether the page may be *shown and quoted*, so the audit reads those too (`robots`, `googlebot` and `bingbot`, with or without an agent prefix in the header):

| Directive | Level | What it costs |
|---|---|---|
| `noindex`, `none` | FIX | Out of the Google and Bing index, so AI Overviews, AI Mode and Copilot can't cite the page. |
| `nosnippet`, `max-snippet:0` | CHECK | No text may be quoted. [Google applies this to AI Overviews and AI Mode](https://developers.google.com/search/docs/appearance/ai-features). |
| `noarchive` (Bing) | CHECK | [Bing leaves the page out of Copilot answers](https://blogs.bing.com/webmaster/september-2023/Announcing-new-options-for-webmasters-to-control-usage-of-their-content-in-Bing-Chat). Google ignores it. |
| `nocache` (Bing) | CHECK | Copilot may show only the URL, title and snippet. |

A `noindex` left over from a staging site is easy to miss, because the page looks perfectly normal in a browser.

The exit code is 1 when there's a `FIX`, so you can run it in CI after a site deploy. Add `--json` for machine-readable output.

## 2. Track mentions in AI answers

Describe your brand, competitors and the questions your buyers ask in a TOML file ([example](examples/invoicing.toml)):

```toml
brand = "Acme Invoicing"
aliases = ["Acme"]
domain = "acme-invoicing.example"
prompts = [
  "What is the best invoicing app for freelancers in India?",
  "How do I send GST-compliant invoices as a freelance designer?",
]

[[competitors]]
name = "Globex Billing"
domain = "globex.example"
```

Then run it live (needs `ANTHROPIC_API_KEY`), keep the answers, and compare next week:

```bash
asv track brand.toml --runs 3 --record answers-week1.json --json > week1.json
# a week later
asv track brand.toml --runs 3 --record answers-week2.json --baseline week1.json
```

Try it now without a key, using the recorded example answers:

```bash
python -m asv track examples/invoicing.toml --replay examples/recordings/invoicing-week1.json --json > week1.json
python -m asv track examples/invoicing.toml --replay examples/recordings/invoicing-week2.json --baseline week1.json
```

```
# AI answer visibility (replay of invoicing-week2.json, 6 answers)

| Brand | Mentioned in | Avg position | Share of voice | Domain cited in | Change |
|---|---|---|---|---|---|
| Globex Billing | 100% | #1.33 | 50% | 0% | +17 pts |
| **Acme Invoicing** (you) | 67% | #1.5 | 33% | 17% | +17 pts |
| Initech Books | 33% | #2.5 | 17% | 0% | -33 pts |

## Prompts where Acme Invoicing never came up

- Globex Billing vs alternatives for a small agency
```

The "never came up" list is the useful part: it's your content brief for next week.

**What the numbers mean**

- **Mentioned in**: share of answers that name you (brand, alias or domain, matched as whole words).
- **Avg position**: when you're named, how many of the tracked brands were named before you, plus one.
- **Share of voice**: your mentions out of all brand mentions in the set.
- **Domain cited in**: share of answers that link to or name your domain.

## How it works

- `asv/robots.py` is a small [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309) robots.txt evaluator. Python's built-in parser matches user agents by substring, so a rule for `Applebot` would wrongly decide for `Applebot-Extended`. AI crawler names overlap like that a lot.
- `asv/crawlers.py` is the crawler list, from [Search Engine Journal's AI crawler list](https://www.searchenginejournal.com/ai-crawler-user-agents-list/558130/) (updated 29 Nov 2026). Crawler names change, so check it every few months.
- `asv/audit.py` fetches robots.txt, llms.txt and the page with the standard library, and reads JSON-LD, robots meta tags and visible text with `html.parser`, plus the page's `X-Robots-Tag` headers.
- `asv/track.py` matches brands with word-boundary regexes, ranks them by first mention, and extracts cited domains from links and bare domain names.

## Honest limits

- **Live tracking asks the model, not the search product.** `asv track` calls the Claude API without web search, so it measures what the model says from what it learned. ChatGPT search, Perplexity or Claude with web search look things up live and can answer differently. Treat the numbers as a trend line, not as what every buyer sees.
- **Answers vary run to run.** That's why `--runs` defaults to 3. Compare weeks with the same prompts, runs and model.
- **The example answers are hand-written.** The companies in `examples/` are fictional and the recordings illustrate the report; they are not real model output.
- **robots.txt is not the only gate.** A CDN or firewall bot filter can block AI crawlers even when robots.txt allows them. If `asv audit` can't load your page, check that first.

## Tests

```bash
python -m unittest discover -s tests -v
```

30 tests cover the robots.txt rules, the page checks, robots meta and header directives, the mention maths and the README example. They run on every push.

## Licence

[MIT](LICENSE).
