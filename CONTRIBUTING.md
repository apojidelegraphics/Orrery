# Contributing

```bash
pip install -e ".[dev,discord]"
pytest -q
```
- Nothing user-specific in code: agents are discovered from `~/.hermes/profiles`; settings go in `~/.hermes/orrery/config.json`.
- Never print, log or return tokens.
- Keep it working on macOS, Windows and Linux (CI runs all three).
- Use made-up agents in examples and screenshots.
