# AI News Digest

**Turn the day's AI and technology headlines into one sourced briefing — fetched locally, summarized by Grok.**

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Powered by Grok API](https://img.shields.io/badge/API-Grok-black)](https://console.x.ai/)
[![Dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen)](#quick-start)
[![Version](https://img.shields.io/badge/version-0.1.0-blue)](CHANGELOG.md)
[![Status](https://img.shields.io/badge/status-active%20development-orange)](#roadmap)

AI News Digest is a small, dependency-free Python CLI. It fetches the latest
stories from public RSS/Atom feeds, normalizes and de-duplicates them, and —
when an xAI API key is configured — asks **Grok** to merge related coverage
and write a concise daily briefing in Markdown, with links back to every
original article. Without a key it still runs: demo mode prints the real
fetched headlines, grouped and numbered by source.

[中文说明](#中文说明) · [Sample output](examples/sample_output.md) · [Changelog](CHANGELOG.md)

## Features

- **Zero dependencies** — pure Python 3.11+ standard library; clone and run.
- **Multiple real sources** — Hacker News, MIT Technology Review, and Ars
  Technica by default; both RSS 2.0 and Atom are supported.
- **Cleaning & de-duplication** — HTML is stripped from titles and summaries,
  and stories are de-duplicated by URL across feeds.
- **Grok-powered briefing** — related stories are merged, key points are
  extracted, and the result is a structured Markdown briefing with sources.
- **Graceful fallback** — no API key, `--demo`, or an API failure all lead
  to a clean headline listing with a clear warning, never a crash.
- **Bilingual output** — `--lang zh` (default) or `--lang en`.
- **Simple configuration** — environment variables or a local `.env` file.

## Demo

No API key? Run it anyway — demo mode lists the real headlines it fetched:

```bash
python main.py --demo --limit 3
```

Excerpt from an actual run (full file: [examples/sample_output.md](examples/sample_output.md)):

```markdown
# AI 与科技新闻每日简报 · 2026-12-10

> 演示模式：未配置 `XAI_API_KEY`，以下仅列出抓取到的新闻标题，不会调用 Grok 生成摘要。

*共 9 条 · 来自 3 个来源*

## MIT Technology Review

1. [A landmark report forecast AI doom by 2030. We checked if it's on track](https://www.technologyreview.com/2026/12/09/1151901/ai-2027-report-checked-if-on-track/)
   - 来源: MIT Technology Review · Wed, 09 Dec 2026 14:54:05 +0000
```

With a key configured, the same command produces a Grok-written briefing
instead of the raw listing, followed by a complete source index.

## Quick Start

Requires Python 3.11 or newer. There is nothing to install.

```bash
git clone https://github.com/<your-username>/grok-ai-news-digest.git
cd grok-ai-news-digest

# Demo mode — real headlines, no key needed
python main.py --limit 3

# Save the digest to a Markdown file
python main.py --limit 5 --output digest.md

# All options
python main.py --help
```

| Option      | Description                                             | Default |
| ----------- | ------------------------------------------------------- | ------- |
| `--limit`   | Max articles taken from each feed                       | `5`     |
| `--output`  | Write the digest to this file instead of stdout         | stdout  |
| `--lang`    | Digest language: `zh` or `en`                           | `zh`    |
| `--model`   | xAI model name                                          | `grok-4`|
| `--timeout` | Network timeout in seconds                              | `30`    |
| `--demo`    | Force headline-list mode even if a key is configured    | off     |

## Configuration

### Get an API key

1. Sign in to the [xAI Developer Console](https://console.x.ai/).
2. Open **API Keys** and create a new key. Complete any account or billing
   setup the console asks for.
3. Keep the key private — never commit it to Git or paste it into issues.

### Configure the tool

Copy the example file and fill in your key:

```bash
cp .env.example .env
```

```dotenv
XAI_API_KEY=your_xai_api_key_here
XAI_MODEL=grok-4
```

Or set environment variables directly:

```bash
# macOS / Linux
export XAI_API_KEY="your_xai_api_key_here"
python main.py
```

```powershell
# Windows PowerShell
$env:XAI_API_KEY = "your_xai_api_key_here"
python main.py
```

`.env` is already listed in `.gitignore`, and real environment variables
take precedence over it.

## How It Uses Grok

Fetching, parsing, and de-duplication happen locally. Only the normalized
items — title, source, publication time, URL, and the feed's own summary —
are sent to Grok through xAI's OpenAI-compatible endpoint
(`https://api.x.ai/v1/chat/completions`). The prompt restricts the model to
those facts; it must not invent details.

Grok is used for:

- **Summarization** — condensing each story's feed summary into the key
  facts a reader needs.
- **Story merging** — recognizing when several outlets cover the same
  event and combining them into one entry.
- **Topic grouping** — organizing the briefing by theme instead of by
  feed order.
- **Importance ranking** — leading with the stories that matter most and
  briefly explaining why each one matters.

Planned Grok usage on the [roadmap](#roadmap): per-story topic
classification (AI research, chips, robotics, policy, open source),
structured importance scores for filtering, and cross-day trend tracking
that asks Grok to compare today's briefing with previous days.

## Architecture

```mermaid
flowchart LR
    A["RSS / Atom feeds"] --> B["Fetch & parse<br/>(urllib + ElementTree)"]
    B --> C["Clean & de-duplicate"]
    C --> D{"XAI_API_KEY set?"}
    D -- "No / --demo" --> E["Demo listing<br/>grouped headlines"]
    D -- "Yes" --> F["Grok API<br/>chat completions"]
    F -- "request fails" --> E
    F -- "OK" --> G["Briefing + source index"]
    E --> H["stdout / Markdown file"]
    G --> H
```

```text
.
├── main.py                     # Fetching, Grok client, rendering, CLI
├── tests/
│   └── test_main.py            # Unit tests (parsing, dedupe, rendering)
├── examples/
│   └── sample_output.md        # Real demo-mode output
├── .github/workflows/ci.yml    # CI: syntax check + unit tests
├── .env.example                # API key configuration template
├── CHANGELOG.md
├── LICENSE                     # MIT
└── README.md
```

Diagnostics (warnings, fallback notices) go to **stderr**; stdout carries
only the digest, so the tool pipes cleanly into files and other programs.

## Roadmap

- [ ] User-configurable `feeds.json` for adding/removing sources
- [x] Sample output and GitHub Actions CI
- [ ] Grok-based topic classification and importance scores
- [ ] Scheduled runs (cron / GitHub Actions) with delivery by email or
      messaging apps
- [ ] Cross-day de-duplication and trend tracking
- [ ] Optional full-text fetching for richer summaries
- [ ] Generated RSS feed and a simple web view of past briefings

## Contributing

Contributions are welcome — bug reports, feed suggestions, and pull
requests alike. Two ground rules:

1. **Standard library only.** New features must not add third-party
   dependencies; that constraint is a deliberate part of the design.
2. **Tests must pass.** Run `python -m unittest discover -s tests -v`
   before opening a pull request, and add tests for new parsing or
   rendering behavior.

## License

Released under the [MIT License](LICENSE).

---

## 中文说明

### 项目介绍

AI News Digest 是一个只用 Python 标准库实现的命令行工具：从 Hacker News、
MIT Technology Review、Ars Technica 等公开 RSS/Atom 源抓取最新科技与 AI
新闻，清洗、去重后，调用 **xAI Grok API** 合并同类报道、提炼要点，生成
一份带原文链接的中文 Markdown 每日简报。

没有 API key 也能运行：演示模式会按来源分组、编号列出真实抓取到的标题；
API 调用失败时会自动回退到标题列表并给出明确警告，不会崩溃。

### 快速开始

需要 Python 3.11+，无需安装任何依赖：

```bash
python main.py --limit 3                 # 演示模式：真实新闻标题列表
python main.py --limit 5 --output digest.md
```

### 配置 Grok API key

1. 在 [xAI 开发者控制台](https://console.x.ai/) 的 API Keys 页面创建 key；
2. `cp .env.example .env`，把 key 填入 `.env` 的 `XAI_API_KEY`；
3. 再次运行 `python main.py` 即会生成 Grok 简报。

请勿把真实 key 提交到 Git——`.env` 已在 `.gitignore` 中忽略。

### Grok 的用途

本地只负责抓取与规范化，发送给 Grok 的仅是标题、来源、时间、链接和订阅
源摘要，并明确要求不得编造。Grok 负责摘要提炼、同一事件的多源合并、
按主题分组和重要性排序；后续计划加入主题分类、重要性评分和跨日趋势
追踪。完整说明见上方英文部分。

### 路线图

可配置新闻源、定时运行与推送、主题分类与趋势追踪、可选全文抓取、
Web 页面与 RSS 输出。详见 [Roadmap](#roadmap)。

### 许可证

MIT License，详见 [LICENSE](LICENSE)。
