# Advanced RAG experiment — Canal Works

## Kick-off

Canal Works answers questions about coworking policies using 15 annotated passages. The Module 3 system embeds the question with BGE, retrieves four passages by cosine similarity, and includes each passage with similarity at least 0.62. Similar rules can share vocabulary while requiring different answers. A question about Sunday registration can pull in weekday sign-in rules. Two-part questions can need sources from different sections.

[Video walkthrough with synthetic narration](https://github.com/EclipseReign/genai-coursework/releases/tag/module-4-advanced-rag-v1)

- **Primary metric, context precision.** Pool relevant passages sent to the generator across answerable questions and divide by the total passages sent for those questions. Higher precision reduces competing rules in the prompt and unnecessary input. The target is at least a 30% relative increase.
- **Guardrail, context recall.** Pool the gold passages included across the same questions and divide by the total gold passages required. Reporting recall prevents a precision gain from hiding missing evidence. Also review answer behavior when the handbook lacks the requested fact.

Both versions use the same corpus, embedding model, questions, labels, maximum of four passages in the generation context, and generator. The fixtures cover literal lookup, paraphrases, similar policies, questions requiring two passages, and unsupported requests. Labels are fixed before the comparison. Tune on calibration cases and report the evaluation split separately. Preserve actual retrieved IDs and measured times in the report output.

## Iterations

1. **Module 3 baseline.** On the 10 calibration queries, the context contained 8 relevant passages out of 14 (57.1% precision). It recovered 8 of the 10 required passages (80% recall). The separate 30-query baseline run found 27 relevant passages in 46 sent (58.7% precision, 90.0% recall).
2. **Pairwise reranking.** Retrieve eight candidates and apply Jina Reranker v1 Tiny Q8 with a score cutoff of 0.10. On calibration the trial retained 3 of 10 required passages and selected seven passages for the answerable questions. A broad topic match could outrank the rule matching a specific day. For instance, the Saturday guest rule scored 0.091, below the cutoff, while weekday registration scored 0.119. A single cutoff did not separate these candidates reliably. [Reranker model](https://huggingface.co/gpustack/jina-reranker-v1-tiny-en-GGUF)
3. **Joint evidence selection.** Retrieve eight by cosine similarity, then present them together with the complete question to Qwen3. The selector returns the minimal set of evidence IDs needed to answer all parts, or an empty list if a fact is missing. The app validates each ID against the retrieved candidates, caps generation context at four, and uses the same final answer prompt and model. On calibration, this selected 9 relevant passages out of 9 sent and recovered 9 of 10 required passages. Both unsupported calibration queries produced an empty context. This configuration was frozen before running the 30 evaluation queries.

The additional model call can catch exclusions and assemble evidence across different sections. It also adds latency and can incorrectly omit a useful passage. The search trace shows which retrieved candidates reached the generator, so a wrong answer can be traced to retrieval, selection, or generation.

## Evaluation results

The paired run used the same index, prompts, and models for all 30 evaluation questions except for the evidence-selection step. The generator was outside the retrieval timer. Review [per-query results](evaluation-results.json) and [calibration results](calibration-results.json).

| Measure | Module 3 baseline | Joint selection |
| --- | ---: | ---: |
| Context precision | 27/46 = 58.7% | 28/28 = 100.0% |
| Context recall | 27/30 = 90.0% | 28/30 = 93.3% |
| Questions with all required passages | 21/24 | 22/24 |
| Unsupported questions with an empty context | 2/6 | 6/6 |
| Median retrieval and selection time | 0.98 s | 3.89 s |

The primary metric gained **41.3 percentage points**, or **70.4% relative** to baseline. Resampling the paired answerable queries 2,000 times gave a 95% bootstrap interval of **+23.5 to +53.7 percentage points**. This interval describes variation within the fixture. A separate baseline run reproduced the same selected source IDs for all 30 queries. The added local model call raised median retrieval time by 2.91 seconds on the measured machine.

| Answerable category | Baseline relevant/sent | Advanced relevant/sent | Baseline required found | Advanced required found |
| --- | ---: | ---: | ---: | ---: |
| Direct lookup | 6/11 | 6/6 | 6/6 | 6/6 |
| Paraphrase | 6/6 | 6/6 | 6/6 | 6/6 |
| Similar policies | 6/16 | 5/5 | 6/6 | 5/6 |
| Two sources | 9/13 | 11/11 | 9/12 | 11/12 |

The after-hours room and Sunday guest question illustrates the reduction in noise. Both approaches retrieve the two required rules. The baseline forwards an additional front-desk policy and weekday registration rule. The improved app forwards only `ROOM-05` and `ACCESS-02`, and the answer cites both. For a room-capacity and cancellation question, the improved selector included the capacity rule but missed the cancellation rule despite retrieving it. It also returned no context for one standalone late-booking question even though the relevant restriction ranked first. The observed 100% precision measures the relevance of passages sent on this fixture. Coverage and final answer accuracy remain distinct.

The existing Module 3 end-to-end suite passed **9/9** with evidence selection enabled. This checks generated text and exact citation IDs for answerable questions, and abstention for unsupported questions. [Generation results](generation-results.json)

## Reproduce

Set up the two local endpoints and build the SQLite index as described in the [Module 3 setup](../module-3-rag/README.md). Commands below run from the repository root in PowerShell with the virtual environment created under `module-3-rag`.

```powershell
$python = ".\module-3-rag\.venv\Scripts\python.exe"
& $python module-4-advanced-rag/benchmark.py --split calibration --out calibration.json
& $python module-4-advanced-rag/benchmark.py --out evaluation.json
$env:RAG_RETRIEVAL_MODE = "select"
& $python module-3-rag/evaluate.py --report generation.json
& $python module-3-rag/app.py
```

Open `http://127.0.0.1:8080/`. Try the Sunday guest and after-hours booking question from `cases.json`, then expand the search details. Starting the app with `RAG_RETRIEVAL_MODE=vector` uses the original similarity filter. The benchmark explicitly sets each mode for every query, so its results do not depend on that environment variable.
