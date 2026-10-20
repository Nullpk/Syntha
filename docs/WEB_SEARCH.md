# Built-in web_search

Nexus agents can call `web_search({"query":"self-contained query"})` through the tool registry. The tool uses Brave's official Web Search API and returns titles, source URLs, and plain-text snippets. It does not launch a browser. Ordinary chat searches use this tool; explicit searches inside the current page still use browser_search.

Setup: obtain a Brave Search API subscription/key at https://api-dashboard.search.brave.com/, then save it in Settings > Provider API Keys > Web Search. Keys use the existing OS-backed vault. Headless installations can instead set BRAVE_SEARCH_API_KEY. Queries go to Brave; provider charges and quotas may apply. No key is bundled, and the current installation has no search key configured.

The tool returns explicit unavailable/authentication/rate-limit/network errors and never silently falls back to browser scraping. Source snippets are untrusted evidence; they do not prove live flight prices, availability, or objective completion. Direct search results are not automatically captured as successful training examples.

This implements a similar search-tool interface, not access to Codex/ChatGPT's private search backend. Official reference: https://api-dashboard.search.brave.com/api-reference/web/search/get

Validation: 56 focused backend tests passed, covering API request format, result normalization, secret-safe errors, missing-key behavior, tool registration, routing without browser use, and prior routing/execution/teacher regressions. Desktop TypeScript/Vite production build passed with the existing dynamic-import warning. API HTTP behavior was tested with mock transport; a live search requires a user-provided key.

The model-based clarification limitations documented in REQUEST_READINESS_PROGRESS.md remain. This tool supplies reliable search transport; it does not itself improve model weights or guarantee semantic task understanding.
