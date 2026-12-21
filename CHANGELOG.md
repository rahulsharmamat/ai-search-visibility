# Changelog

## 0.2.0 (2026-12-21)

- `asv audit` now reads robots meta tags (`robots`, `googlebot`, `bingbot`) and `X-Robots-Tag` headers. `noindex` and `none` are a `FIX` (exit code 1): the page can't be cited in Google's AI features or Copilot. `nosnippet`, `max-snippet:0`, and Bing's `noarchive` and `nocache` are flagged as `CHECK`.
- The "training crawlers blocked, you stay citable" verdict is no longer shown when the page is `noindex`, because then it isn't citable.
- A custom fetcher may return `(status, text)` or `(status, text, x_robots_tag_values)`.

## 0.1.0 (2026-12-14)

- First release: `asv audit` (AI crawler access via an RFC 9309 robots.txt evaluator, JSON-LD, llms.txt, raw-HTML text) and `asv track` (mention rate, position, share of voice and cited domains from Claude answers, with replay and week-on-week baselines).
