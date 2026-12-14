"""AI crawler robots.txt tokens, grouped by what blocking them costs you.

Source: Search Engine Journal's AI crawler list, updated 29 Nov 2026
https://www.searchenginejournal.com/ai-crawler-user-agents-list/558130/
Check it (and each operator's own docs) when you update this file.
"""

# Purpose buckets, ordered by how much blocking them hurts AI search visibility.
SEARCH = "search"      # builds the index an AI assistant cites answers from
USER = "user"          # fetches a page when a person asks the assistant to
TRAINING = "training"  # collects data to train future models

PURPOSE_LABEL = {
    SEARCH: "AI search indexing",
    USER: "User-triggered fetch",
    TRAINING: "Model training",
}

# (robots.txt token, operator, purpose)
CRAWLERS = [
    ("OAI-SearchBot", "OpenAI", SEARCH),
    ("Claude-SearchBot", "Anthropic", SEARCH),
    ("PerplexityBot", "Perplexity", SEARCH),
    ("Applebot", "Apple", SEARCH),
    ("Meta-WebIndexer", "Meta", SEARCH),
    ("Amzn-SearchBot", "Amazon", SEARCH),
    ("DuckAssistBot", "DuckDuckGo", SEARCH),
    ("MistralAI-Index", "Mistral AI", SEARCH),
    ("Bingbot", "Microsoft", SEARCH),
    ("ChatGPT-User", "OpenAI", USER),
    ("Claude-User", "Anthropic", USER),
    ("Perplexity-User", "Perplexity", USER),
    ("MistralAI-User", "Mistral AI", USER),
    ("GPTBot", "OpenAI", TRAINING),
    ("ClaudeBot", "Anthropic", TRAINING),
    ("Google-Extended", "Google", TRAINING),
    ("Applebot-Extended", "Apple", TRAINING),
    ("Meta-ExternalAgent", "Meta", TRAINING),
    ("Amazonbot", "Amazon", TRAINING),
    ("MistralAI-Training", "Mistral AI", TRAINING),
    ("CCBot", "Common Crawl", TRAINING),
]
