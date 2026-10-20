# Axiomatic Design Document

> **Historical proposal — superseded by [Drift](https://github.com/atyronesmith/drift).** Axiomatic is no longer maintained. Drift implements the core rule compilation, classifier distillation, and standalone Python export capabilities. This document preserves the original design, including proposals that were not implemented. See the [repository status notice](../README.md) and [Drift's hybrid framework documentation](https://github.com/atyronesmith/drift/blob/main/docs/HYBRID.md) for current context.

## Problem Statement

Modern CI/CD pipelines increasingly need natural language capabilities — summarizing READMEs, classifying issues, generating descriptions, extracting structured data from unstructured text. Today these tasks require cloud LLM API calls, which introduce three hard constraints:

1. **Availability** — GitHub Actions runners, air-gapped environments, and edge deployments have no LLM API access
2. **Cost** — even cheap models (GPT-4o-mini at $0.15/1M input tokens) add up when called per-commit across hundreds of repos
3. **Latency** — API round-trips add 1-5 seconds per call, compounding in matrix CI jobs

These constraints force a choice: either skip the intelligence entirely (boilerplate text, no classification) or pay the API tax. Axiomatic introduces a third option: **compile LLM intelligence into self-contained artifacts — small models, decision trees, or deterministic code — that run without network access.**

## Prior Art: Lessons from Drift and Denoise

Axiomatic doesn't start from scratch. Two sibling projects have already explored the spectrum from LLM to deterministic code, and their findings shape this design.

### Drift: The Entropy Boundary

[Drift](https://github.com/atyronesmith/drift) measures LLM output variance and auto-generates deterministic replacements. Its core insight: **most LLM output tokens are deterministic extraction, not reasoning.** Token-level entropy probing reveals which output fields the model copies from input (entropy < 0.1 bits) versus which it reasons about (entropy > 0.5 bits). The findings:

- **63% of output fields** in typical structured tasks can be replaced by regex/literal/mapping rules
- **Textual drift wildly overstates functional drift** — 33% exact match but 96.7% functional equivalence across 30 runs
- **Tiered rule extraction works**: literal → regex → keyword → mapping → conditional → classifier → LLM fallback
- Compiled hybrid engines (rules + focused LLM) achieve **50-90% latency reduction** with identical quality on reasoning fields

Drift's distillation viability framework:

| Functional Equivalence | Action |
|------------------------|--------|
| >99% | Distill to code — LLM adds cost without value |
| 95-99% | Distill common path, LLM as fallback |
| 80-95% | Keep LLM, measure variance risk |
| <80% | Model unreliable — fix prompt/task first |

**What Axiomatic inherits from Drift:**
- The entropy-based decision boundary for choosing artifact type
- Tiered rule types (literal, regex, keyword, mapping, conditional, classifier)
- The compiler pattern — generating standalone `.py` engines from specs
- Confidence-gated escalation — classifiers handle high-confidence cases, LLM handles edge cases

### Denoise: Pattern Discovery Without ML

[Denoise/logdigest](https://github.com/atyronesmith/denoise) pre-digests log data for RAG pipelines. It achieves 83% token reduction on Ansible logs using **zero ML dependencies** — pure regex patterns loaded from JSON, with corpus-driven discovery via Drain3. Key architectural decisions:

- **Rules, not ML, for determinism** — same input always produces same output, auditable, no model loading
- **Signal-first classification** — when a pattern could be noise or signal, signal wins (asymmetric safety)
- **JSON patterns as supply-chain artifacts** — reviewed, validated, versioned, schema-checked
- **Entropy pre-flight as decision gate** — measure corpus entropy before investing in processing
- **Auto-discovery pipeline** — `logdigest discover` mines patterns from corpora, classifies them, validates against held-out data, exports to JSON

**What Axiomatic inherits from Denoise:**
- Pattern files as versionable artifacts (not embedded in code)
- The discovery pipeline pattern — use data to generate rules, not hand-write them
- Schema validation of generated artifacts
- The signal-first safety principle for classification tasks

### The Gap Axiomatic Fills

Drift handles **output-side** compression (replacing low-entropy LLM output with rules). Denoise handles **input-side** compression (stripping low-entropy content before processing). Both operate at the entropy floor — they extract what's deterministic and leave the rest to the LLM.

Axiomatic addresses the middle ground: **tasks where the LLM is needed at build time but not at runtime.** The LLM's reasoning is captured once (into a model, a decision tree, or generated code) and the artifact runs independently forever after.

```
                    Denoise                 Axiomatic               Drift
                    (input side)            (build time)            (output side)
                    ┌──────────┐            ┌──────────┐            ┌──────────┐
Raw Input ────────> │ Strip    │ ──clean──> │ Compiled │ ──rules──> │ Extract  │
                    │ noise    │   input    │ artifact │   + LLM    │ fields   │
                    │ (regex)  │            │ (model/  │   fallback │ (regex/  │
                    │          │            │  code/   │            │  rules)  │
                    │          │            │  tree)   │            │          │
                    └──────────┘            └──────────┘            └──────────┘
                    Zero deps               Model or code           Rules + LLM
                    83% reduction           No runtime LLM          50-90% savings
```

## Design Principles

### 1. Right artifact for the right task

Not every task needs a neural network. Drift proved that 63% of structured output fields are rule-extractable. Denoise proved that pattern discovery from corpora produces production-quality classifiers without any ML. The artifact type should match the task's entropy profile:

| Task Entropy | Artifact Type | Example |
|-------------|---------------|---------|
| Zero (deterministic extraction) | Generated code (regex, literal) | Operator detection from K8s YAML |
| Low (finite categories) | Decision tree → if/else code | Issue classification by component |
| Medium (constrained generation) | Fine-tuned small model | README summarization |
| High (open-ended reasoning) | LLM required at runtime | Code review, architecture critique |

Axiomatic's task framework supports three artifact backends:
- **`neural`** — LoRA fine-tuning, produces a model adapter (for generative tasks)
- **`tree`** — train a decision tree on gold labels, export as code via m2cgen (for classification)
- **`rules`** — use an LLM to generate deterministic code that replicates its reasoning (for extraction/pattern matching)

### 2. Compile prompts, don't run them

A well-crafted prompt to GPT-4o encodes domain knowledge. Fine-tuning transfers that knowledge into model weights. But for many tasks, the knowledge can be captured more efficiently:

- **Rules backend**: the LLM writes a Python function that handles all future inputs. The prompt is compiled to code. This is what we already did unconsciously with QuickPat's `analyzer.py` — we used LLM reasoning to figure out that `inferenceservice` means OpenShift AI, then encoded it as keyword matching.
- **Tree backend**: the LLM generates gold labels, a decision tree learns the mapping, m2cgen exports it as pure Python/C/Go with zero dependencies.
- **Neural backend**: the LLM generates gold labels, a small model learns to replicate them via LoRA. The prompt is compiled to weights.

### 3. Tasks as the unit of work

Each distillation target is a **task** — a self-contained module with:
- A **scraper** that collects raw input data
- A **prompt template** that defines the gold label format for the teacher model
- An **evaluator** that measures output quality
- A **config** specifying artifact type, base model (if neural), and export format

Tasks are independent. Adding a new task doesn't touch existing code.

### 4. Entropy as the decision boundary

Drift's token-level entropy probing provides the empirical basis for choosing artifact type. Before committing to a training pipeline, probe the task:

1. Run the LLM N times on sample inputs
2. Capture token-level logprobs
3. Compute per-field entropy
4. Fields with entropy < 0.1 → rules backend
5. Fields with entropy 0.1-0.5 → tree backend
6. Fields with entropy > 0.5 → neural backend (or keep the LLM)

This reuses Drift's probing infrastructure directly. `drift probe` answers "what artifact type should Axiomatic produce?"

## The Three Backends

### Rules Backend (Zero Dependencies)

For tasks where the LLM's reasoning can be expressed as deterministic code. The LLM is the compiler, the output is a Python module.

**Pipeline:**
1. Collect sample inputs and expected outputs
2. Prompt the LLM: "Given these 50 examples of input→output, write a Python function that produces the correct output for any input of this type"
3. Validate the generated function against held-out examples
4. If accuracy > threshold, ship the function. If not, iterate the prompt or escalate to tree/neural.

**Output artifact:** A `.py` file with a `process(input) -> output` function. Zero runtime dependencies.

**Applicable to:** Operator detection, field extraction, format classification, pattern matching — anything where Drift shows entropy < 0.1.

**Relationship to Drift:** This is Drift's `compile` command generalized. Drift compiles hybrid specs (rules + LLM prompts) into standalone engines. Axiomatic's rules backend compiles task definitions into standalone functions using the same principle.

### Tree Backend (Minimal Dependencies)

For classification tasks with finite output categories. A decision tree trained on LLM-generated gold labels, exported as source code.

**Pipeline:**
1. Collect input data (scraper)
2. Generate gold labels via teacher LLM
3. Extract features (TF-IDF, keyword counts, structural features)
4. Train a decision tree or logistic regression
5. Export via m2cgen to pure Python/C/Go

**Output artifact:** A `.py` file with inlined model weights and a `classify(input) -> label` function. Only dependency is the language runtime.

**Applicable to:** Issue triage, log domain detection, severity classification — anything with finite categories.

**Relationship to Drift:** Drift's tiered classification (Tier 1 keyword, Tier 2 logistic regression, Tier 3 LLM) is exactly this pattern. Drift's safety classifier achieves 47.8% → 1.3% false positive rate reduction using inline logistic regression with confidence-gated LLM escalation. Axiomatic formalizes and generalizes this.

**Relationship to Denoise:** Denoise's `logdigest discover` pipeline (Drain3 mining → classification → regex export) is a domain-specific implementation of the tree backend. Axiomatic could subsume this as a `log-classifier` task.

### Neural Backend (Full ML Stack)

For generative tasks where the output is free-form text. Teacher-student distillation via LoRA fine-tuning.

**Pipeline:**
1. Collect input data (scraper)
2. Generate gold labels via teacher LLM
3. Fine-tune a small model (0.5B-2B params) with LoRA
4. Export: LoRA adapter (Phase 1), ONNX (Phase 2), GGUF (Phase 3)

**Output artifact:** Model weights (adapter or merged). Requires transformers/ONNX/llama.cpp at inference time.

**Applicable to:** README summarization, commit message generation, description writing — anything that produces free-form text.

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

## Base Model Selection (Neural Backend)

The model must run on a GitHub Actions runner (2-core CPU, 7GB RAM) in < 10 seconds.

| Model | Parameters | Quantized Size | License | Notes |
|-------|-----------|---------------|---------|-------|
| Qwen2.5-0.5B | 494M | ~350MB (Q4) | Apache 2.0 | Strong instruction following |
| SmolLM2-360M | 360M | ~250MB (Q4) | Apache 2.0 | Optimized for edge |
| Qwen2.5-1.5B | 1.5B | ~1GB (Q4) | Apache 2.0 | Better quality, still fits |
| Granite-3.3-2B | 2B | ~1.4GB (Q4) | Apache 2.0 | Red Hat/IBM alignment |

**Recommended: Qwen2.5-0.5B.** Step up to 1.5B if quality is insufficient.

LoRA keeps training efficient — only 1-5% of parameters are trained. Multiple task adapters can share a single base model. This aligns with InstructLab's approach (LAB methodology uses LoRA for knowledge/skill injection).

## Motivating Use Case Revisited

With three backends, the five planned tasks map to different artifact types:

| Task | Generative? | Backend | Output Artifact |
|------|-------------|---------|-----------------|
| `readme-summarizer` | Yes | neural | LoRA adapter (350MB) |
| `issue-classifier` | No | tree | Pure Python if/else (~10KB) |
| `operator-detector` | No | rules | Python function (~5KB) |
| `commit-describer` | Yes | neural | LoRA adapter |
| `chart-describer` | Yes | neural | LoRA adapter |

The non-generative tasks produce artifacts with **zero ML dependencies** — pure Python files that run anywhere. The generative tasks produce small models that need a runtime but no API.

## Training Data Strategy

### For `readme-summarizer` (neural)

**Source:** GitHub READMEs from Helm chart repositories. rh-ai-quickstart org (~30 repos), CNCF projects, Artifact Hub charts.

**Target:** 200-500 README/summary pairs. Small models with LoRA learn narrow tasks from surprisingly few examples.

**Gold label generation:**
1. Scrape README.md files from target repos
2. Filter: skip READMEs under 100 chars or over 50K chars
3. Send each to GPT-4o with the task prompt
4. Validate: exactly 2 sentences, under 280 chars
5. Human spot-check ~10%

For short/generic READMEs, augment with Chart.yaml description, docs/ content, GitHub repo description, values.yaml comments.

### For `operator-detector` (rules)

**Source:** QuickPat's existing test fixtures — Helm chart templates with known operator requirements.

**Gold labels:** The mapping from template content to required operators (already encoded in QuickPat's `operators.py` but could be more nuanced with LLM reasoning).

**Pipeline:** Prompt the LLM with 50 chart→operator examples, ask it to write a Python function. Validate against held-out charts.

### For `issue-classifier` (tree)

**Source:** Jira issues from FIELDCTO project.

**Gold labels:** LLM classifies each issue by component. Train a logistic regression on TF-IDF features. Export via m2cgen.

**Confidence gating:** Following Drift's pattern, the classifier handles high-confidence cases (>95%). Below-threshold cases include a hint for LLM fallback: "tentatively classified as 'infrastructure' (72% confidence) — verify or correct."

## Inference Strategy

### Rules and Tree Backends

No inference runtime needed. The output is a `.py` file that runs on stdlib Python. Import and call.

### Neural Backend

**Phase 1: Python + transformers** — load base model + LoRA adapter. Heavy (~2GB for PyTorch) but simple.

**Phase 2: ONNX Runtime** — export merged model to ONNX. Runtime is ~50MB vs PyTorch's 2GB.

**Phase 3: GGUF + llama.cpp** — maximum portability. Single binary, no Python needed.

## Integration with QuickPat

1. **Rules/tree artifacts** — vendor directly into QuickPat as Python modules. No external dependency.
2. **Neural artifacts** — publish LoRA adapter as GitHub Release. CI downloads and caches. `quickpat create --summarize` calls locally if installed, falls back to boilerplate if not.

## Relationship to the Broader Ecosystem

### Drift → Axiomatic Pipeline

Drift's probing infrastructure answers "what artifact type should I produce?" Axiomatic produces the artifact. The natural workflow:

1. `drift probe` a task — capture token-level entropy
2. `drift synthesize` — identify deterministic fields
3. If most fields are low-entropy → `axiomatic distill --backend rules`
4. If classification → `axiomatic distill --backend tree`
5. If generative → `axiomatic distill --backend neural`

### Denoise as an Axiomatic Task

Denoise's pattern discovery pipeline (`logdigest discover`) is a domain-specific implementation of Axiomatic's rules backend. A future `log-noise-classifier` task in Axiomatic could generalize this — given a log corpus, produce a JSON pattern set using the same Drain3 mining + classification pipeline.

### InstructLab

InstructLab aligns general-purpose models with broad domain knowledge. Axiomatic trains tiny models for specific tasks. The training mechanics overlap (LoRA, synthetic data). A future integration could use InstructLab's taxonomy format.

### vLLM Semantic Router / AI Factory Model Tiering

The AI Factory architecture uses Granite SLMs for triage and large models for reasoning. This is the runtime analog of Axiomatic's build-time approach: use the smallest artifact that handles the task.

### Compiled AI (DSPy, LLM+P, TypeChat)

DSPy compiles intent into optimized prompts. LLM+P translates natural language into PDDL for classical solvers. TypeChat forces structured output via TypeScript interfaces. These are all points on the same spectrum Axiomatic operates on — replacing unconstrained LLM inference with structured, deterministic execution. Axiomatic's rules backend is closest to LLM+P: use the LLM once to write the program, then run the program.

### m2cgen / Edge ML Compilers

m2cgen exports trained ML models (linear, SVM, decision tree) to pure source code. TFLite Micro and Apache TVM compile models to bare-metal C++. Axiomatic's tree backend uses m2cgen for export; the neural backend could eventually target TVM for edge deployment.

## Information-Theoretic Foundation

Drift's THEORY.md establishes the unifying principle: **all three projects exploit the gap between data entropy and processing capacity.**

- **Denoise** (input side): strips low-entropy content. Impact bounded by input redundancy.
- **Drift** (output side): replaces low-entropy LLM tokens with rules. Impact bounded by output determinism.
- **Axiomatic** (build time): captures LLM reasoning into the smallest artifact that preserves it. Impact bounded by task complexity.

Shannon's source coding theorem sets the floor: you cannot compress past information content. When functional equivalence is >99%, the LLM is a constant-function generator with expensive overhead — replace it with code. When functional equivalence is low, the LLM is doing non-trivial work — keep it, or train a small model to approximate it.

Drift's finding that "textual drift wildly overstates functional drift" (33% exact match, 96.7% functional equivalence) means most tasks are closer to the deterministic end than they appear. The default assumption should be "this can probably be compiled" until entropy probing proves otherwise.

## Open Questions

1. **Backend selection heuristic** — can we automate the rules/tree/neural decision based on a quick entropy probe, or does it always require human judgment?
2. **Multi-task models** — can one 0.5B model serve multiple neural tasks via different LoRA adapters, or should each get its own merged model?
3. **Evaluation methodology** — ROUGE scores? LLM-as-judge? Functional equivalence (Drift's approach)? Per-backend evaluation will differ.
4. **Model update cadence** — for neural: retrain when inputs change? For rules: re-generate when the LLM prompt improves? For tree: retrain when label distribution shifts?
5. **Drift integration depth** — should Axiomatic depend on Drift directly, or reimplement the probing/synthesis it needs? Shared library vs. independent tools with compatible interfaces.

## References

- [Drift](https://github.com/atyronesmith/drift) — LLM variance measurement, hybrid rule extraction, compiled engines
- [Denoise/logdigest](https://github.com/atyronesmith/denoise) — corpus-driven pattern discovery, zero-dependency log classification
- [QuickPat](https://github.com/atyronesmith/quickpat) — first consumer of distilled artifacts
- [InstructLab](https://github.com/instructlab) — Red Hat's model alignment framework
- [m2cgen](https://github.com/BayesWitnesses/m2cgen) — model-to-code generation for classical ML
- [DSPy](https://github.com/stanfordnlp/dspy) — compiled AI, prompt optimization
- [LoRA](https://arxiv.org/abs/2106.09685) — Low-Rank Adaptation for parameter-efficient fine-tuning
- [Qwen2.5 Technical Report](https://arxiv.org/abs/2412.15115) — base model family
- FIELDCTO-1244 — Jira epic tracking this project
- FIELDCTO-1015 — parent epic (Validated Patterns & AI Quickstarts Research)
