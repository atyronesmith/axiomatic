# AGENTS.md — Axiomatic

## Project Overview

Axiomatic compiles LLM capabilities into self-contained artifacts — deterministic code, decision trees, or small fine-tuned models — that run without API keys. It's a build-time tool: use a large LLM once to produce an artifact, then run the artifact forever.

Part of a trilogy with [Drift](https://github.com/atyronesmith/drift) (output-side entropy reduction) and [Denoise](https://github.com/atyronesmith/denoise) (input-side entropy reduction).

## Architecture

- **CLI entry point:** `axiomatic/cli.py` — Click-based, subcommands: `scrape`, `label`, `distill`, `infer`, `list`
- **Three backends:**
  - `rules` — iterative test-driven code generation (LLM writes code → test → fix → repeat)
  - `tree` — decision tree/logistic regression trained on gold labels, exported via m2cgen
  - `neural` — LoRA fine-tuning of small models (0.5B-2B params)
- **Tasks:** `axiomatic/tasks/<name>/` — each task has `prompt.py` (prompt templates) and `scraper.py` (data collection)
- **Distillation pipeline:** `axiomatic/distill/` — dataset generation and training
- **Inference:** `axiomatic/infer/engine.py` — inference with distilled models (neural backend only)

## Key Design Decisions

- **Backend chosen by task entropy** — rules for deterministic extraction, tree for classification, neural for generation
- **Rules backend is the primary capability** — most real-world tasks are classification/extraction, not generation
- **The iterative code gen loop is a compiler, not an agent** — write code, test, fix, repeat. No tool selection or planning.
- **Multi-language output** — rules backend can emit Python or Go via `--lang` flag
- **Drift's probing infrastructure decides backend** — `drift probe` measures token entropy, which determines rules vs tree vs neural

## First Consumer: QuickPat

QuickPat has 5 LLM call sites. Axiomatic targets all 5:
- `_llm_check_operators` (pipeline.py) → rules backend
- `_llm_predict_drift` (pipeline.py) → rules backend
- `_llm_classify_secrets` (pipeline.py) → tree backend
- `_llm_review_secrets` (pipeline.py) → rules backend
- README summarization (generator.py) → neural backend

## Testing

```bash
pytest
```

## Security

- API keys via environment variables only (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`)
- Pre-commit hook runs gitleaks to block secrets
- Model files never committed to git
- Generated code artifacts should be reviewed before shipping
