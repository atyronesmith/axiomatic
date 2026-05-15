# Axiomatic

Distill LLM capabilities into small, deployable artifacts that run without API keys.

## The Problem

LLM APIs are powerful but often unavailable where you need them — CI runners, air-gapped environments, cost-sensitive pipelines. Many LLM tasks in production are narrow: summarize this README, classify this issue, extract these fields. A 200B parameter model is overkill. A 0.5B model fine-tuned on gold labels from a large model can match quality for these targeted tasks at a fraction of the cost.

## How It Works

1. **Scrape** — collect raw input data (e.g. GitHub READMEs)
2. **Label** — use a large LLM (GPT-4o, Claude) to generate gold-standard outputs
3. **Distill** — fine-tune a small model (Qwen2.5-0.5B, SmolLM2) on the labeled data using LoRA
4. **Deploy** — the distilled model runs on CPU in CI, edge, or anywhere Python runs

Each distillation target is a **task** — a self-contained module with its own prompt template, data scraper, and evaluation criteria.

## Installation

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone git@github.com:atyronesmith/axiomatic.git
cd axiomatic
uv sync
```

## Usage

```bash
# List available tasks
axiomatic list

# Scrape training data
axiomatic scrape readme-summarizer -s https://github.com/rh-ai-quickstart -n 200

# Generate gold labels with a large model
axiomatic label readme-summarizer -p openai -m gpt-4o

# Fine-tune a small model
axiomatic distill readme-summarizer -b Qwen/Qwen2.5-0.5B --epochs 3

# Run inference
axiomatic infer readme-summarizer ./path/to/README.md
```

## Tasks

| Task | Description | Status |
|------|-------------|--------|
| `readme-summarizer` | 2-sentence README summaries for CI-generated docs | Planned |

## Architecture

```
axiomatic/
├── cli.py                  # Click CLI (scrape, label, distill, infer, list)
├── distill/
│   ├── dataset.py          # Gold label generation pipeline
│   └── train.py            # Fine-tuning with PEFT/LoRA
├── infer/
│   └── engine.py           # Inference engine
└── tasks/
    └── readme_summarizer/  # First task: README → 2-sentence summary
        ├── prompt.py       # Prompt templates for gold labeling
        └── scraper.py      # GitHub README scraper
```

## Why "Axiomatic"?

An axiom is a self-evident truth that doesn't need proof. A distilled model is a self-contained capability that doesn't need an API call.

## License

TBD
