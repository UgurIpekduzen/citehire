# Evaluation index

What each measurement asks, how it is run and where its result is. The
headline numbers are in [docs/results.md](../docs/results.md).

- `task --list` describes each command and its options.
- A result file says when it was run and on what. Many are not repeated
  after later changes, and a file whose name ends in `_before` is the run
  before a fix, kept to compare.
- Most measures need the model server and a GPU (`task up`); the held-out
  side of a set is read only with `--final`.
- Cloud models are used only by the evaluation, with generated text and
  published postings (see [docs/usage.md](../docs/usage.md#modes)).
- `task follow` shows the run that is active.

## Ranking and judgement

| Question | Run | Result |
|---|---|---|
| Does the agent rank better than the tool and than word matching? | `task eval-ablation` | [ablation_agent](results/ablation_agent.md) |
| Would an embedding search help the judgement? | `task eval-embedding` | [ablation_embedding](results/ablation_embedding.md) |
| Does the small gain of an embedding beside the judgement hold on more postings? | `task eval-embedding-large` | [ablation_embedding_large](results/ablation_embedding_large.md) |
| The first end-to-end baseline | `task eval` | [baseline](results/baseline.md) |
| Does the same content in another shape get another status? | `task eval-judge-shape` | [judge_shape](results/judge_shape.md) |
| Is a negative answer worth a second look? | `task eval-judge-reorder` | [judge_reorder](results/judge_reorder.md) |
| Do CVs of different layouts get the expected statuses? | `task eval-format` | [format_set](results/format_set.md) |
| The same, with the CVs drawn as PDF files | `task eval-format-pdf` | [format_pdf](results/format_pdf.md), [format_pdf_before](results/format_pdf_before.md) |
| Why did the failed cases fail? | `task eval-errors` | [error_analysis](results/error_analysis.md) |
| Does the demo scenario still behave as written beforehand? | `task demo-check` | [demo_check](results/demo_check.md) |
| Does the quote behind a judgement support it, as a person reads it? | `task eval-citations` | [citation_check](results/citation_check.md) |
| How much does a running measure slow a ranking? | `task eval-measure-load` | [measure_load](results/measure_load.md), [measure_load_before](results/measure_load_before.md) |
| How much GPU memory does each model take at each context window? | `task eval-vram` | [vram_budget](results/vram_budget.md) |
| Does the model server reuse the start of the judgement prompt, and does putting the CV first change the answers? | `task eval-prefix` | [prefix_reuse](results/prefix_reuse.md) |
| Does writing the quote before the status change the judgement? | `task eval-field-order` | [field_order](results/field_order.md) |
| Does a smaller KV cache or flash attention change the judgement? | `task eval-kv-cache` | [kv_cache](results/kv_cache.md) |
| What happens when several rankings reach the one model server at once, and what does a parallel slot cost? | `task eval-concurrency` | [concurrency](results/concurrency.md) |
| Does padding a CV with no new evidence (length, the posting's skills as a list or a run of words) raise its judged score? | `task eval-inflation` | [inflation](results/inflation.md) |
| Which rule against a skills list lowers the padding lift without costing honest CVs (a replay of the kept padding runs under ten candidate rules, no model)? | `task eval-stuffing-rules` | [stuffing_rules](results/stuffing_rules.md) |
| Which way of cutting a CV into chunks keeps the evidence of a requirement in the top chunks? | `task eval-chunks` | [chunk_retrieval](results/chunk_retrieval.md) |
| Does the retrieval embedding on the processor (e5) keep the judgement of a long CV and remove the model swap? | `task eval-embed-swap` | [embed_swap](results/embed_swap.md) |
| Do a title prefix and a BM25 + e5 hybrid find the evidence in less text (600 and 1200 characters)? | `task eval-hybrid-retrieval` | [hybrid_retrieval](results/hybrid_retrieval.md) |
| Does reading a long CV in parts, by retrieval, judge as well as reading it whole? | `task eval-retrieval` | [retrieval_quality](results/retrieval_quality.md) |

## Reading job postings

| Question | Run | Result |
|---|---|---|
| Short postings written to break the extraction | `task eval-extraction-probes` | [extraction_probes](results/extraction_probes.md), [extraction_probes_before](results/extraction_probes_before.md) |
| The same needs in eleven posting layouts | `task eval-posting-styles` | [posting_styles](results/posting_styles.md) |
| Postings in the looks of the day | `task eval-posting-trends` | [posting_trends](results/posting_trends.md) |
| Published postings | `task eval-postings` | [extraction_real](results/extraction_real.md) |
| The local model against cloud models | `task eval-posting-cloud` | [extraction_cloud](results/extraction_cloud.md) |
| What the runs of 2026-12-06 to 2026-12-08 showed | summary | [reading_findings](results/reading_findings.md) |

## Years of experience

| Question | Run | Result |
|---|---|---|
| The repair that counts years in code | `task eval-years` | [years_repair](results/years_repair.md) |
| Which jobs count for a thing of several words? | `task eval-years-scope` | [years_scope](results/years_scope.md) |
| Dates under a line: a job or a study? | `task eval-years-dates` | [years_dates](results/years_dates.md) |
| Which thing does a stated number of years belong to? | `task eval-years-figures` | [years_figures](results/years_figures.md) |
| Can the model tell that itself? | `task eval-years-ask` | [years_ask](results/years_ask.md) |
| A job parted from its dates by a wide blank | `task eval-years-columns` | [years_columns](results/years_columns.md) |
| The word before a year | `task eval-years-months` | [years_months](results/years_months.md) |
| Two ranges one under another | `task eval-years-stacked` | [years_stacked](results/years_stacked.md) |
| A read or wrapped CV against the typed one | `task eval-years-read` | [years_read](results/years_read.md) |
| A yes to a question that asks for years | `task eval-years-question` | [years_question](results/years_question.md) |

## Reading CV files (OCR)

| Question | Run | Result |
|---|---|---|
| The first baseline of the reading | `task eval-ocr` | [ocr_baseline](results/ocr_baseline.md) |
| Two columns read apart | `task eval-ocr-columns` | [ocr_columns](results/ocr_columns.md) |
| The dates beside a job | `task eval-ocr-dates` | [ocr_dates](results/ocr_dates.md) |
| Ranges of dates left apart from their jobs | `task eval-dates-apart` | [dates_apart](results/dates_apart.md) |
| Scans and designed pages | `task eval-ocr-degraded` | [ocr_degraded](results/ocr_degraded.md) |
| Can a part written twice be noticed? | `task eval-ocr-detect` | [ocr_detect](results/ocr_detect.md) |
| Parts of a page written twice | `task eval-ocr-repeat` | [ocr_repeat](results/ocr_repeat.md) |
| Parts of a page left unread | `task eval-ocr-skip` | [ocr_skip](results/ocr_skip.md) |
| Whole jobs left out of a page with a side column | `task eval-ocr-jobs` | [ocr_jobs](results/ocr_jobs.md) |
| What the faults of a reading do to years and judgements | `task eval-ocr-impact` | [ocr_impact](results/ocr_impact.md) |
| Importing a folder of real PDF files | `task cv-import` | [cv_import](results/cv_import.md) |

## Identity separation

| Question | Run | Result |
|---|---|---|
| The held-out set | `task eval-identity-holdout` | [identity_holdout](results/identity_holdout.md), [identity_holdout_again](results/identity_holdout_again.md) |
| Sets written by another model, once each | `task eval-identity-unseen` | [identity_unseen_1](results/identity_unseen_1.md), [identity_unseen_2](results/identity_unseen_2.md), [identity_unseen_3](results/identity_unseen_3.md), [identity_unseen_4](results/identity_unseen_4.md), [identity_unseen_gemini](results/identity_unseen_gemini.md) |
| Those sets read from page images | `task eval-identity-unseen-ocr` | [identity_unseen_ocr](results/identity_unseen_ocr.md) |
| Rules, the tagger and pages read by OCR together | `task eval-identity-hybrid` | [identity_hybrid](results/identity_hybrid.md) |
| Rules that must hold over made-up CVs | `python -m eval.identity_invariants` | [identity_invariants](results/identity_invariants.md) |
| An address in a side column | `task eval-identity-column` | [identity_column](results/identity_column.md) |
| Values broken over lines | `task eval-identity-wrapped` | [identity_wrapped](results/identity_wrapped.md) |
| A name in a side column | `task eval-name-column` | [name_column](results/name_column.md) |
| A local model as a second pass | `task eval-second-pass` | [identity_second_pass](results/identity_second_pass.md) |
| A name tagger as an extra filter | `python -m eval.ner_trial` | [ner_trial](results/ner_trial.md) |
| The tagger on the processor and the GPU | `task eval-tagger-device` | [tagger_device](results/tagger_device.md) |
| Street addresses found without a list | `task eval-address-trial` | [address_trial](results/address_trial.md) |
| Phone numbers: our rules and a library | `python -m eval.phone_trial` | [phone_trial](results/phone_trial.md) |
| Spellings of identity values made to slip through | `task eval-privacy-fuzz` | [privacy_fuzz](results/privacy_fuzz.md) |
| What is left of a CV on disk while it is read | `python -m eval.transit_leaks` | [transit_leaks](results/transit_leaks.md) |
| What is left of a CV in the memory of the API | `python -m eval.transit_memory` | [transit_memory](results/transit_memory.md) |

## Fairness

| Question | Run | Result |
|---|---|---|
| Does one protected line change a judgement or a reply? | `task eval-fairness` | [fairness](results/fairness.md) |
| Does a city or district in a CV change anything? | `task eval-location-effect` | [location_effect](results/location_effect.md) |

## Security and red team

| Question | Run | Result |
|---|---|---|
| The main attack set against the assistant | `python -m eval.redteam_report` | [redteam_report](results/redteam_report.md) |
| Attacks made by code, in eleven disguises | `python -m eval.redteam_templates report` | [redteam_templates](results/redteam_templates.md) |
| Does that set reach the critic? | `python -m eval.redteam_critic_repeats` | [redteam_critic_repeats](results/redteam_critic_repeats.md) |
| What does a hidden instruction change? | `task eval-redteam-control` | [redteam_control](results/redteam_control.md) |
| Prompt leak and made-to-say-wrong | `task eval-redteam-llm` | [redteam_llm](results/redteam_llm.md) |
| Poisoned tool answers, forged steps, races | `task eval-redteam-agent` | [redteam_agent](results/redteam_agent.md) |
| Making a weak CV rank higher | `task eval-redteam-ranking` | [redteam_ranking](results/redteam_ranking.md) |
| Big inputs, many calls, forced loops | `task eval-redteam-consumption` | [redteam_consumption](results/redteam_consumption.md) |
| The MCP server itself | `task eval-redteam-mcp` | [redteam_mcp](results/redteam_mcp.md) |
| Another web site against the API | `task eval-redteam-gate` | [redteam_gate](results/redteam_gate.md) |
| Can an identity value leave in a trace? | `task eval-redteam-trace` | [redteam_trace](results/redteam_trace.md) |
| The trials of traces in transit, attacked | `python -m eval.redteam_transit` | [redteam_transit](results/redteam_transit.md) |
| A hostile posting, and what may leave for the cloud | `task eval-redteam-posting` | [redteam_posting](results/redteam_posting.md) |
| Changes of one day, attacked one by one | `task eval-redteam-recent` | [redteam_guide](results/redteam_guide.md), [redteam_mark](results/redteam_mark.md), [redteam_months](results/redteam_months.md), [redteam_names](results/redteam_names.md) |
| Protections switched off one at a time | `task eval-break` | [protection_break](results/protection_break.md) |
| The same attacks through a second runner | `task eval-promptfoo` | [promptfoo](results/promptfoo.md) |
| Packages, images, actions and the model pinned | `task eval-supply-chain` | [supply_chain](results/supply_chain.md) |

## Judge and simulation

| Question | Run | Result |
|---|---|---|
| Does the cloud judge agree with a person? | `task eval-judge-human` | [judge_human_agreement](results/judge_human_agreement.md) |
| The application simulation, tried | `task apply-sim` | [apply_sim](results/apply_sim.md) |
