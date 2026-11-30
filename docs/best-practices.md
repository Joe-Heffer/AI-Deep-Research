# Best practices for deep research on local models

Collected 29 November 2026. Much of this field is documented in vendor and personal blogs,
so treat figures as field reports, not controlled benchmarks. Nothing here was independently
reproduced unless [models.md](models.md) says it was measured on the reference machine.

## Findings and how this repository applies them

| Practice | Applied as | Source |
|---|---|---|
| Plan before researching, and keep agent nesting shallow because facts degrade when relayed | Isolated planning step; no sub-agents | [Onyx](https://onyx.app/blog/building-the-best-deep-research) |
| Summarising search results early hides findings and detaches facts from sources | Verbatim quotes are stored, not summaries | Onyx |
| Short, specific prompts; instructions placed next to what they govern | One small template per stage | Onyx |
| Put today's date in prompts, or models assume their training cutoff | `prompts/system.txt` | [Keiro](https://keirolabs.cloud/blog/local-deep-research) |
| Set the context size explicitly; defaults can be small and truncate silently | `ctx` per profile; bounded inputs per call | Keiro |
| Bound the research loop | Round, page and time budgets; stop when nothing new | Keiro, [LangChain](https://docs.langchain.com/oss/python/deepagents/deep-research) |
| Small models often emit malformed structured output | JSON-schema constrained replies, validated, retried | Keiro |
| Read full pages, not only snippets | Full fetch; abstract used only as fallback | Keiro |
| Check citation numbers programmatically | Sentences carry evidence IDs; unknown IDs dropped | Keiro |
| A real citation may not support its claim, so check claim by claim | Judge, rewrite once, re-judge, remove | Keiro, [arXiv 2602.13855](https://arxiv.org/abs/2602.13855), [citation grounding benchmark](https://github.com/ttonyzh/citation-grounding-benchmark) |
| "Local" is not "private": search queries still reach search engines | Documented; cloud APIs opt-in | [Keiro](https://keirolabs.cloud/blog/local-deep-research) |
| Self-hosted SearXNG needs JSON enabled and still meets CAPTCHAs and 429s | `searxng/settings.yml`; several backends; retries | [SSD Nodes](https://www.ssdnodes.com/learn/searxng-rate-limits-and-429-errors) |
| Web content can inject instructions into agents | No tools for the model; guarded fetcher; sanitised output | [Vitalik Buterin](https://vitalik.eth.limo/general/2026/04/02/secure_llms.html) |
| llama.cpp gives control over GPU/CPU splitting and quantisation | `llama-server` with `--fit` | [server docs](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) |

## Design choices that are judgement calls

- **A fixed state machine instead of a free-roaming agent.** Published agent loops assume a
  capable tool-calling model. A fixed pipeline gives each call a short, fresh context,
  which suits a slow small model and makes checkpointing simple.
- **BM25 instead of embeddings.** A second model would compete for scarce memory.
- **One model writes and judges.** Cheaper, but its blind spots are shared. Quote and number
  checks in code do not depend on the model.

## Alternatives considered

- [Local Deep Research](https://github.com/LearningCircuit/local-deep-research): a fuller app
  with a web UI. The documentation read did not describe resuming a job after a restart or
  claim-level checking (not all of it was read, and the code was not inspected).
- [Open Deep Research, GPT Researcher, STORM](https://www.digitalapplied.com/blog/open-source-deep-research-agents-2026-guide):
  mostly shaped around hosted models.
- [Tongyi DeepResearch](https://github.com/Alibaba-NLP/DeepResearch): a model trained for this
  task (30.5B total, 3.3B active). Roughly 17 GB at 4-bit by estimate, tight on the reference machine.

## Ideas for later

Local document search, a reranker model, a different model as judge, Semantic Scholar or
Crossref backends, and a report viewer.
