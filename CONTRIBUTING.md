# Contributing

```bash
pip install -e ".[dev,discord]"
pytest -q
```
- Nothing user-specific in code: agents are discovered from `~/.hermes/profiles`; settings go in `~/.hermes/orrery/config.json`.
- Never print, log or return tokens.
- Keep it working on macOS, Windows and Linux (CI runs all three).
- Use made-up agents in examples and screenshots.

## Versioning
Orrery uses MAJOR.MINOR.PATCH, but the middle number never goes past 9: after 1.9.x comes 2.0.0. Fixes bump the last number (1.0.0 → 1.0.1); new features bump the middle one (1.0.x → 1.1.0).
