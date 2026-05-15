# Axiomatic Design Document

## Problem Statement

Modern CI/CD pipelines increasingly need natural language capabilities — summarizing READMEs, classifying issues, generating descriptions, extracting structured data from unstructured text. Today these tasks require cloud LLM API calls, which introduce three hard constraints:

1. **Availability** — GitHub Actions runners, air-gapped environments, and edge deployments have no LLM API access
2. **Cost** — even cheap models (GPT-4o-mini at $0.15/1M input tokens) add up when called per-commit across hundreds of repos
3. **Latency** — API round-trips add 1-5 seconds per call, compounding in matrix CI jobs

These constraints force a choice: either skip the intelligence entirely (boilerplate text, no classification) or pay the API tax. Axiomatic introduces a third option: **compile the intelligence into a small, self-contained model that runs on CPU without network access.**

## Motivating Use Case: QuickPat README Generation

[QuickPat](https://github.com/atyronesmith/quickpat) converts Red Hat AI Quickstarts into Validated Patterns — GitOps-driven OpenShift deployments. Its CI pipeline generates 6 patterns on every push to `main` and publishes each to a `generated/<name>` branch on GitHub.

Each generated branch needs a README.md. The current approach uses boilerplate text with a link to the original quickstart's README. This works but produces generic, unhelpful descriptions. The real value would be a 2-sentence summary of what the quickstart actually does — its purpose, architecture, and key components.

The quickstart READMEs vary wildly in quality and structure. Some are detailed (RAG: LlamaStack + PGVector + vLLM inference pipeline). Some are minimal ("A Helm chart for Kubernetes"). Extracting a useful summary requires comprehension, not regex.

**Why not just call an LLM from CI?**
- GitHub Actions has no LLM API access by default
- Adding API keys to CI secrets creates a dependency on external services
- The task is narrow enough that a 200B parameter model is extreme overkill
- The README content changes only when the quickstart changes (rarely)

**Why not cache LLM output?**
- Viable but brittle — cache invalidation, stale summaries, manual refresh
- Doesn't generalize to other tasks (issue classification, commit messages, etc.)

**Why a small model?**
- A 0.5B parameter model fine-tuned on gold labels can match large model quality for narrow tasks
- Runs in seconds on a GitHub Actions runner's CPU (no GPU needed)
- No API keys, no network dependency, no per-call cost
- The same approach generalizes to any narrow text task

## Design Principles

### 1. Compile prompts into models

A well-crafted prompt to GPT-4o encodes domain knowledge: what a good summary looks like, what to include, what to skip, the right tone and length. Fine-tuning transfers that encoded knowledge into model weights. The result is a "compiled prompt" — a self-contained artifact that produces the same output class without the original prompt or the large model.

### 2. Tasks as the unit of work

Each distillation target is a **task** — a self-contained module with:
- A **scraper** that collects raw input data (e.g. GitHub READMEs)
- A **prompt template** that defines the gold label format for the teacher model
- An **evaluator** that measures output quality
- A **config** specifying base model, training hyperparameters, and export format

Tasks are independent. Adding a new task (e.g. "classify Jira issues by component") doesn't touch existing code — you create a new directory under `tasks/` with the four components above.

### 3. Teacher-student distillation

The pipeline follows a standard knowledge distillation pattern:

```
                  ┌──────────────┐
  Raw Data ─────> │ Teacher LLM  │ ─────> Gold Labels
  (READMEs)       │ (GPT-4o)     │        (2-sentence summaries)
                  └──────────────┘
                         │
                         ▼
                  ┌──────────────┐
  Gold Labels ──> │ Student Model│ ─────> Fine-tuned Weights
  + Raw Data      │ (Qwen 0.5B) │        (LoRA adapter)
                  └──────────────┘
                         │
                         ▼
                  ┌──────────────┐
  New Input ────> │ Inference    │ ─────> Output
  (unseen README) │ (CPU, no API)│        (2-sentence summary)
                  └──────────────┘
```

### 4. LoRA for efficiency

Full fine-tuning a 0.5B model requires significant compute and produces a full model copy. LoRA (Low-Rank Adaptation) trains only a small adapter (typically 1-5% of parameters) that's merged at inference time. Benefits:

- Training is feasible on a single consumer GPU or even CPU
- The adapter is small (10-50MB vs 1GB+ for full weights)
- Multiple task adapters can share a single base model
- Aligns with Red Hat's InstructLab approach (LAB methodology uses LoRA for knowledge/skill injection)

## Base Model Selection

The model must be small enough to run on a GitHub Actions runner (2-core CPU, 7GB RAM) with acceptable latency (< 10 seconds per inference).

### Candidates

| Model | Parameters | Quantized Size | License | Notes |
|-------|-----------|---------------|---------|-------|
| Qwen2.5-0.5B | 494M | ~350MB (Q4) | Apache 2.0 | Strong multilingual, good instruction following |
| SmolLM2-360M | 360M | ~250MB (Q4) | Apache 2.0 | Hugging Face, optimized for edge |
| Qwen2.5-1.5B | 1.5B | ~1GB (Q4) | Apache 2.0 | Better quality, still fits in CI RAM |
| Granite-3.3-2B | 2B | ~1.4GB (Q4) | Apache 2.0 | Red Hat/IBM, strong on enterprise text |

### Selection Criteria

1. **RAM budget** — must fit in 7GB with overhead for tokenizer + inference runtime
2. **Instruction following** — the model must reliably produce exactly 2 sentences, no preamble
3. **License** — Apache 2.0 for unrestricted use in CI
4. **Ecosystem** — must work with transformers + PEFT for training, ONNX or GGUF for inference

**Recommended starting point: Qwen2.5-0.5B.** Smallest viable model, strong instruction following, Apache 2.0. If quality is insufficient, step up to 1.5B. The Granite family is interesting for Red Hat alignment but the 2B model may be tight on CI RAM.

## Training Data Strategy

### For `readme-summarizer`

**Source:** GitHub READMEs from Helm chart repositories. The rh-ai-quickstart org has ~30 repos. Broader: CNCF projects, Artifact Hub charts, awesome-helm lists.

**Target dataset size:** 200-500 README/summary pairs. Small models with LoRA can learn narrow tasks from surprisingly few examples (50-100 can work, 200+ gives robustness).

**Gold label generation:**
1. Scrape README.md files from target repos
2. Filter: skip READMEs under 100 chars or over 50K chars
3. Send each to GPT-4o (or Claude) with the task prompt
4. Validate: check output is exactly 2 sentences, under 280 chars
5. Human spot-check ~10% for quality

**Prompt for gold labels:**
```
You are a technical writer. Given a GitHub README, produce a 2-sentence summary.
Sentence 1: what the project does (purpose, not implementation).
Sentence 2: what makes it notable or different.
No preamble. No bullet points. Plain text only.
```

### Data augmentation

For READMEs that are too short or generic ("A Helm chart for Kubernetes"), also scrape:
- Chart.yaml description field
- First paragraph of any docs/ directory
- GitHub repo description
- values.yaml comments (often more descriptive than the README)

Concatenate available context and summarize the composite.

## Inference Strategy

### Phase 1: Python + transformers

Use the `transformers` library directly. Load base model + LoRA adapter, run inference. Simple, no extra dependencies beyond what's already in the project.

```python
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

base = AutoModelForCausalLM.from_pretrained("Qwen/Qwen2.5-0.5B")
model = PeftModel.from_pretrained(base, "./models/readme-summarizer")
tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen2.5-0.5B")

inputs = tokenizer(prompt, return_tensors="pt")
outputs = model.generate(**inputs, max_new_tokens=100)
summary = tokenizer.decode(outputs[0], skip_special_tokens=True)
```

**Tradeoff:** transformers loads PyTorch, which is heavy (~2GB). Acceptable for local dev and CI where we control the environment.

### Phase 2: ONNX Runtime (future)

Export the merged model to ONNX for faster CPU inference without PyTorch dependency. ONNX Runtime is ~50MB vs PyTorch's 2GB. This matters for GitHub Actions cache budgets and cold-start time.

### Phase 3: GGUF + llama.cpp (future)

Export to GGUF for maximum portability. A Go or Rust binary with llama.cpp bindings could replace the Python runtime entirely. This is the "compiled to native" endgame — a single binary that takes a README and outputs a summary.

## Integration with QuickPat

Once a `readme-summarizer` model is trained and exported:

1. **CI integration** — add a step to QuickPat's `generate-patterns.yml` workflow:
   ```yaml
   - name: Generate README summary
     run: |
       pip install axiomatic
       axiomatic infer readme-summarizer /tmp/${{ matrix.quickstart }}-pattern/docs/source-readme.md \
         > /tmp/${{ matrix.quickstart }}-pattern/SUMMARY.txt
   ```
   The generator reads SUMMARY.txt and embeds it in the pattern's README.md.

2. **Local integration** — `quickpat create --summarize` calls the model locally if installed, falls back to boilerplate if not.

3. **Model distribution** — publish the LoRA adapter (or merged GGUF) as a GitHub Release artifact on the axiomatic repo. CI downloads it once and caches.

## Generalizing Beyond README Summarization

The same pipeline applies to any narrow text-to-text task:

| Task | Input | Output | Potential Use |
|------|-------|--------|---------------|
| `readme-summarizer` | GitHub README | 2-sentence summary | CI-generated docs |
| `issue-classifier` | Jira/GitHub issue text | Component label | Auto-triage |
| `commit-describer` | Git diff | 1-line commit message | Pre-commit hooks |
| `chart-describer` | Helm Chart.yaml + values.yaml | Description paragraph | Chart registry |
| `operator-detector` | Kubernetes YAML | Required operators list | Deployment analysis |

Each is a new task directory with its own scraper, prompt, and eval. The training infrastructure is shared.

## Relationship to Existing Work

### InstructLab

Red Hat's InstructLab uses the LAB methodology (taxonomy-driven synthetic data + LoRA fine-tuning) to align models with domain knowledge. Axiomatic is conceptually similar but optimized for a different point in the design space:

- **InstructLab** — align a general-purpose model with broad domain knowledge (enterprise, legal, medical)
- **Axiomatic** — train a tiny model to do one specific task extremely well

The training mechanics overlap (LoRA, synthetic data from a teacher model). A future integration could use InstructLab's taxonomy format for defining tasks.

### vLLM Semantic Router

The Helix financial agent (Vincent Caldeira) uses vLLM Semantic Router for model tiering — Granite SLMs for triage, large models for complex reasoning. This is the runtime analog of what Axiomatic does at build time: use a small model for the narrow task, reserve large models for tasks that need them. The AI Factory reference architecture formalizes this as "model tiering."

### Model Tiering in Enterprise AI

The AI Factory v2 architecture uses Granite SLMs for triage/routing and Large Reasoning Models for implementation. This pattern — small model for classification, large model for generation — is the same principle Axiomatic applies to CI/CD. The difference is that Axiomatic's small models are task-specific (fine-tuned) rather than general-purpose (pretrained SLM).

## Open Questions

1. **Quantization format** — Q4_K_M vs Q8 vs FP16 for CI inference. Need to benchmark quality vs speed tradeoff on GitHub Actions hardware.
2. **Multi-task models** — Can one 0.5B model serve multiple tasks via different LoRA adapters, or should each task get its own merged model? Adapter switching adds complexity but saves disk.
3. **Evaluation methodology** — How to measure summary quality objectively? ROUGE scores? LLM-as-judge (circular but practical)? Human eval at scale is expensive.
4. **Model update cadence** — How often to retrain? When new quickstarts are added? On a schedule? Only when quality degrades?
5. **Red Hat model preference** — Should we default to Granite models for Red Hat alignment, even if Qwen benchmarks better at this size? The Granite-3.3-2B may be worth the extra RAM if quality is meaningfully better.

## References

- [QuickPat](https://github.com/atyronesmith/quickpat) — the first consumer of distilled models from this project
- [InstructLab](https://github.com/instructlab) — Red Hat's model alignment framework, similar training mechanics
- [LoRA: Low-Rank Adaptation of Large Language Models](https://arxiv.org/abs/2106.09685) — the PEFT method used for fine-tuning
- [Qwen2.5 Technical Report](https://arxiv.org/abs/2412.15115) — base model family
- FIELDCTO-1244 — Jira epic tracking this project
- FIELDCTO-1015 — parent epic (Validated Patterns & AI Quickstarts Research)
