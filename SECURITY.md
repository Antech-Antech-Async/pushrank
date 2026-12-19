# Security Policy

## Reporting a Vulnerability

Please do not open public GitHub issues for security vulnerabilities. Report them privately to **hello@push-rank.com** with reproduction steps and impact details.

## Privacy & Local-First Guarantees

- **Master Profile Vault (`~/.pushrank/profile.json`)** stays strictly on your local machine.
- **MCP mode (`pushrank mcp`)** requires zero external API keys; your AI agent handles inference.
- **CLI BYOK mode (`pushrank tailor`)** strips contact PII (`full_name`, `email`, `phone`, `location`, `linkedin`, `github`) before sending sanitized career evidence, requires explicit consent, and stores keys outside repositories at `~/.config/pushrank/byok.env` (`0600`).
- **LaTeX rendering** uses zero `--shell-escape` and compiles inside isolated temporary directories.
- Never commit personal CVs, real contact data, or API keys to pull requests.
