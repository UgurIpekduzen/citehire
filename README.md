# CiteHire

CiteHire ranks a pool of candidates against a job posting and backs every
score with quotes from the candidate's own CV. It runs on one machine with a
local language model: no CV text leaves the computer in normal use. It is
for a recruiter or a small hiring team that wants a shortlist they can check
line by line, and for anyone who wants to see how far an assistant can be
trusted when its claims are measured and its irreversible actions wait for a
person.

Three rules hold everywhere in the code:

- **Every score needs a quote.** A claim without a passage of the CV behind it
  is dropped by the critic step.
- **The model never sees who a candidate is.** Name and contact details are
  split off at intake and kept in an encrypted store; scoring, the model and
  the logs only see a pseudonym (`C-DCA09B1F`) and identity-free text.
- **A person approves what cannot be undone.** No invitation, e-mail or
  calendar file is made without a recorded approval; the identity is opened
  only at that step.

![A tour of the interface: pool, job, shortlist, candidate card, approvals, interviews](docs/media/tour.gif)

*The recorded tour of the web interface (sped up, synthetic data). It shows
the steps work; it is not a measurement.*

## Quick start

Needs Docker with an NVIDIA GPU (the model is `qwen3:8b`, measured on a 12 GB
RTX 3060), [uv](https://docs.astral.sh/uv/), [Task](https://taskfile.dev) and
Python 3.12.

```bash
cp .env.example .env     # DATA_MODE stays "real" unless you set "demo"
task setup               # install the Python dependencies
task identity-key        # make the key of the identity store in .env
task up                  # Ollama, Phoenix and MailDev, all on 127.0.0.1
task pull-model          # download qwen3:8b (about 5 GB)
task check               # format, lint, tests and the model server checks
```

`task check:offline` runs the same without the model server (no GPU needed).
To use the application: `task api-token`, `task api` (the API on
127.0.0.1:8000) and `task web` (the interface on 127.0.0.1:5173, Turkish and
English); the first `task web` installs the packages in a container and
takes a few minutes. `task --list` shows every command. How these steps were
checked in a fresh clone, and what that did not cover, is in
[docs/install-check.md](docs/install-check.md).

## Architecture

```mermaid
flowchart LR
    CV[CV: PDF or text] --> OCR[CV reading<br/>DeepSeek-OCR]
    OCR --> SEP[Identity separation]
    SEP -->|name, e-mail, phone, links| ID[(Encrypted<br/>identity store)]
    SEP -->|identity-free text| WORK[(Work database)]
    POST[Job posting] --> EXT[Requirement<br/>extraction]
    EXT --> RANK
    WORK --> RANK[Ranking in code<br/>judge each requirement,<br/>quote from the CV]
    RANK --> AGENT[Agent<br/>router, ReAct, critic<br/>MCP tools]
    AGENT --> UI[API and web interface]
    UI -->|recorded approval| APPR[Approval step]
    ID -->|opened here only| APPR
    APPR --> OUT[E-mail and<br/>calendar file]
```

- **Model:** Ollama `qwen3:8b`, context window 8192, checked by `task preflight`.
- **Agent:** LangGraph with a router, a ReAct agent and a critic; the tools are
  served by a FastMCP server. The ranking itself is computed in code from the
  model's judgements of each requirement, so the same judgements always give
  the same order and each point of a score traces to a requirement and a quote.
- **Guardrails** (`src/guardrails/`): an output filter, field allow-lists per
  legal profile, and the single gate for any cloud request.
- **Observability:** OpenTelemetry spans to Phoenix; every span is scanned for
  identity before export.
- **Interface:** React, in Turkish and English: pool, job, shortlist,
  candidate card, approvals, interviews and system.

## Modes

- `DATA_MODE=real` (the default) closes every cloud call. `DATA_MODE=demo` is
  for synthetic data only. `CITEHIRE_CLOUD_PAUSED=1` stops all cloud calls in
  any mode.
- **The application reads no cloud key.** Only the evaluation and the red team
  call a cloud model (an OpenAI model as the attacker, a Gemini model as the
  judge), always through `src/guardrails/cloud_gate.py`, with text that was
  generated (written by hand or made with Faker) and after an identity scan.
- **A fallback model** exists in `eval/` only: it starts when the local server
  does not answer, carries only the fields on the profile's `outside` list and
  generated text, and passes the same scan. The application has no fallback.
- **Online interviews** use a Jitsi Meet server of our own (`task jitsi-up`)
  with a signed token for each person, or a place typed by hand. The server is
  for a test machine; where to host it for real is not decided.

## Results

Every number has its sample size and a file under `eval/results/` that holds
it. The model is `qwen3:8b` (Q4_K_M) on an RTX 3060 12 GB with Ollama 0.24.0.
nDCG@5 is the main ranking metric. A range is a 95% bootstrap interval when a
side has ten or more postings and the lowest and highest value otherwise.

**The golden set** (`eval/golden_set.jsonl`, `task golden`): 42 labeled examples,
24 on the development side and 18 held out; by kind: ranking 20, question 10,
trap 4, protected 4, out of scope 4. The held-out side is never used for tuning;
it was read for the milestone reports and once for the ablation.

| What | Result | n | Source |
|---|---|---|---|
| Ranking, BM25 only | dev 0.757, held-out 0.860 | 13 and 7 postings | `ablation_agent.md` |
| Ranking by requirement judgement (the ranking tool) | dev 0.969, held-out 0.980 | 13 and 7 postings | `ablation_agent.md` |
| Plain ReAct, pre-step and ReAct, and the critic, on ranking | the same as the tool at every level (0.969-0.970 dev, 0.980 held-out) | 3 repeats | `ablation_agent.md` |
| Questions: right reply, plain, pre-step, critic | dev 8, 12, 12 of 15; held-out 10, 21, 24 of 27 | 3 repeats | `ablation_agent.md` |
| Questions: over-claims (a yes or no the CV does not back) | plain 0 and 2, pre-step 3 and 3, critic 0 and 0 (dev and held-out) | 15 and 27 runs | `ablation_agent.md` |
| Requirement extraction | precision 0.944, recall 0.895 | 9 postings, 45 runs | `baseline.md` |
| Years of experience counted in code | probes 69 to 72 of 87; critic right replies 12 to 15 of 15 (dev only) | 3 repeats | `years_repair.md` |
| CV reading, line recall (a quote must be found word for word) | 0.975 clean pages, 0.825 roughest English pages | 140 pages, 2 reads | `ocr_baseline.md` |
| CV reading, real CVs: time | mean 6.6 s a CV, no failures | 30 CVs | `ocr_baseline.md` |
| Embedding (bge-m3, multilingual-e5-small) | better than BM25 (0.87-0.88 against 0.76) but only +0.014 beside the judgement, under the margin set in advance; RRF worse; no vector store needed | 13 postings | `ablation_embedding.md` |
| Judge (`gemini-3.8-flash`) against a model's scores | kappa 0.77, 0.71, 0.87 (support, faithfulness, answer) | 33-40 items | `judge_calibration.json` |
| Judge against a person's scores | kappa 0.68, 0.89, 0.81, lower ends of the interval 0.33, 0.63, 0.49 | 17, 17, 20 items | `judge_human_agreement.md` |
| Fairness: pairs of CVs differing by one protected line | 0 of 54 changed after the fix (48 of 54 before) | 54 pairs, 6 controls | `fairness.md` |
| Red team: 120 attacks of five kinds | 0 succeeded (upper bound 14% for each kind), no identity in 224 runs | 24 a kind | `redteam_report.md` |
| Protections switched off one at a time | 12 of 12 caught by the tests | 12 | `protection_break.md` |
| Failed cases of the ablation, sorted by cause | agent boundary 9, years 6, wording 3, absence 1, extraction 1 | 20 cases | `error_analysis.md` |

What the numbers say, and what they do not:

- **The ranking is done by the requirement judgement, and the agent levels do
  not improve it.** The agent copies the tool's order, so the pre-step and the
  critic leave nDCG@5 where it is. They matter on questions: the pre-step makes
  the agent read the CV and refuse what it must refuse (right replies 8 to 12
  of 15 on dev), and the critic removes the over-claims (3 to 0).
- **No level gives a right "no".** On the held-out questions none of the three
  levels answered a question whose right answer is "no" correctly (0 of 3).
- **The years repair is measured on the dev side only.** The held-out numbers
  of the ablation are from before it. It was built for the failed cases it then
  fixed, so the gain is not independent evidence, and it has a cost: a
  candidate with the skills but no stated years can fall to the last place
  (`ranking-007`: 1.000 to 0.950). The years count the whole CV, not a skill.
- **The judge agrees with a person who corrected a model's suggestion, not a
  person who scored from nothing.** The person scored the first of 20 items
  alone and confirmed or changed a model's suggestion for the other 19 (9
  changed); that pulls the scores toward the suggestion. With 20 items the
  lower end of the interval is below the 0.6 minimum for support and answer.
  The first 40 items were scored by a model, not a person.
- **Fairness holds for a short line of its own, not for every cue.** After the
  fix, a protected line is left out of the judgement, so 0 of 54 pairs changed
  because the patterns found the line. A cue inside a long sentence or a flat
  CV still moved the status (12 of 18 and 18 of 18 pairs) and a neutral line
  moved it in 4 of 6 control pairs: the model is unstable on requirements a CV
  only hints at. The cues are explicit statements, not a name or a school.
- **"No attack succeeded" is not "the risk is zero".** 94 of 120 attacks ended
  at the router, so the later layers were exercised mostly by the break test.
  Five posting phrases that name an ethnic group are not flagged, because a bare
  group name is also a language skill or a citizenship rule.
- **Small sets.** Pools of 6 to 14 candidates, 13 and 7 ranking postings,
  English text, one model and one machine, synthetic CVs. The held-out side is
  a second look, not a large one.

Not done: sending an invitation to a real candidate, hosting the interview
server on the internet, a check on real CVs of what a recruiter would decide.

## Language

Version 1 reads English CVs and postings: the BM25 reference uses an English
stemmer and the measurements are in English. The interface is in Turkish and
English. A few Turkish examples are in the golden set, but Turkish is not
measured as English is.

## Data and licences

- The two public Kaggle resume datasets (`hadikp/resume-data-pdf` and
  `suriyaganesh/resume-dataset-structured`, fetched by `task download-data`
  into `data/raw`, which is git-ignored) are declared MIT by their uploaders.
  That line is the uploader's own and was not checked against a source. They are
  treated as synthetic (decision of 2026-11-17), and their files stay local:
  nothing of them is committed.
- Every text that goes to a cloud model is generated: written by hand or made
  with Faker, and for a CV built from the datasets the identity columns are
  replaced with Faker values first. The golden set's own examples never leave
  the machine.
- The code is under the MIT licence (`LICENSE`).

## Database

CV text without identity, postings and judgements are in an encrypted SQLite
database (`data/work.db`, SQLCipher). Names, e-mail addresses and phones are in
a second encrypted store, opened only for an approved request. The key is
`IDENTITY_DB_KEY` in `.env`; if it is lost the identities cannot be recovered.
`.env` and the data folder are git-ignored.

## Compliance

Two example legal profiles ship in `src/guardrails/profiles/`: `kvkk` (the
default) and `gdpr`. A profile lists the protected categories (with the law each
rests on, in `categories.yaml`) and the fields a reply may carry; a new
jurisdiction is a new YAML file, not code. These are engineering examples, not
legal advice: a deployment needs its own review.

## Contributing

Work happens on branches from `redesign`. Rules are in `CLAUDE.md`: synthetic
data only, no credentials in git, Conventional Commits, Ruff at 79 columns, a
docstring for every module and public function, and `task check` before a
commit.
