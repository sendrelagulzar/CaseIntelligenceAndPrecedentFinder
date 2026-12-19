# AGENTS.md

1. backend/app/models.py is the single source of truth for all request/response schemas, field names, and enums. Never invent new field names or endpoint paths.
2. Wrap every external LLM/embedding API call in try/except with a short timeout and fall back deterministically to rules, keywords, templates, or seed records on error or missing API key.
3. Track execution mode ("live_llm" or "fallback") cleanly without crashing when offline or rate-limited.
4. Strictly enforce domain out-of-scope rules: never auto-send replies to customers and never auto-close or mutate engineering bugs.
5. Only edit the files explicitly named in the active task prompt, and run the requested verification command before finishing.
