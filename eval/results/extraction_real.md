# Requirement extraction on real postings

Measured on 2026-12-06 with `task eval-postings -- --path
data/real-postings/postings.jsonl --repeat 3` (qwen3:8b, temperature 0,
seed 0; the three repeats still differ a little, so counts are sums). The eight postings are real,
English, from eight companies; they and their expected lists stay in the
git-ignored `data/real-postings/` (the postings are third-party text with
no checked license). The expected lists were written by the assistant from
the posting text alone, not signed by a person, and after the first
outputs of the same postings had been seen, so they are a reference to
argue with, not a held-out set.

| | 12-posting set (2026-11-23) | 8 real postings |
|---|---|---|
| precision | 0.971 | 0.517 (154/298) |
| recall | 0.895 | 0.431 (154/357) |
| importance right (of matched) | 0.971 | 0.981 |
| min years right (of matched) | not changed | 1.000 |
| protected phrase in the final list | 0 | 0 |

Counts are summed over three repeats. Per posting (gold, predicted,
matched): 81/34/19, 48/18/15, 21/24/12, 51/57/15, 18/18/18, 30/63/21,
81/63/39, 27/21/15.

## What goes wrong

- **Lists in brackets are cut short.** A line such as "Pandas, NumPy, SciPy,
  Scikit-Learn" or "OpenAI, Gemini, or Claude APIs, RAG, LangChain" gives
  one or two names; most of the recall is lost here.
- **Tasks and traits become requirements.** "Managing the project lifecycle",
  "team player", "live in Bursa" and the product's own work (feed, content
  moderation) come out as skills; most of the lost precision is here.
- **Section labels as names** ("GenAI & LLM Tooling", "Modern Workflow").
- **A lone "Preferred" section is lost** in one posting, and "(preferred)"
  after a language is read as required elsewhere.
- **A general "N years of experience"** has no skill to hang on and is
  dropped.

Importance and years are right when an item is found, so the work is in
finding the items: splitting lists in code, and refusing a line that is a
task or a trait.

A measure fault found on the way: the run counted "a single provider" as a
marital-status leak (all 3 repeats) because it used the raw check and not
the one the extraction uses; it now uses `statements.categories_of`.
