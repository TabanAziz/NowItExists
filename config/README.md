# Client settings

- `vibe.toml`: settings for Mistral Vibe 3.2.8.
- `vibe_request.txt`: the system text that Vibe sends with these settings, recorded with `src/nie_record.py`. Our own system prompt is the first line under "Use-case instructions"; the rest comes from Vibe (Mistral AI, Apache License 2.0).
- `vibe_request_short.txt`: the same with every optional part of Vibe switched off, used in the added check (`src/11_request_text.py`).
- `claude_request.txt`: what Claude Code 2.1.358 sends to Claude Haiku 5.5. If it is signed in with an account, as in the study, it also adds the account's e-mail address.

Paths in the recorded texts are shortened.
