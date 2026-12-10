# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-10

### Added

- Initial release of AI News Digest, a standard-library-only Python CLI.
- RSS 2.0 and Atom feed fetching with HTML cleaning and link de-duplication.
- Default feeds: Hacker News, MIT Technology Review, and Ars Technica.
- Demo mode that lists real fetched headlines when no API key is configured.
- Grok-powered briefing generation through xAI's OpenAI-compatible API
  (`https://api.x.ai/v1`), with automatic fallback to the headline listing
  when the API call fails.
- CLI options: `--limit`, `--output`, `--lang` (`zh`/`en`), `--model`,
  `--timeout`, and `--demo`.
- `.env` file support for `XAI_API_KEY` and `XAI_MODEL`.
- Sample demo output under `examples/sample_output.md`.
- Unit tests for feed parsing, de-duplication, and rendering, plus a GitHub
  Actions CI workflow.
