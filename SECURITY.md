# Security

Orrery reads bot tokens from your Hermes profiles' `.env` files so the status daemon can update Discord and Telegram. It keeps them in memory only, never prints or logs them, and never returns them from the API.

The API listens on 127.0.0.1 and requires the token in `~/.hermes/orrery/token`. To reach it from another device, put it behind a private network like Tailscale, never the open internet.

Found a problem? Please open a private security advisory on GitHub rather than a public issue.
