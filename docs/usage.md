# Using CiteHire

The short start is in the [README](../README.md). This page holds the rest:
the steps of a development setup, the two roles and the approval queue,
adding CVs, the demo, the application simulation, the modes and the database.

## Setup and daily use

For development, the steps one by one:

```bash
task setup               # install the Python dependencies
task identity-key        # make the key of the identity store in .env
task up                  # Ollama, Phoenix and MailDev, all on 127.0.0.1
task pull-model          # download qwen3:8b and the reading model deepseek-ocr (about 12 GB)
task check               # format, lint, tests and the model server checks
```

`task check:offline` runs the same without the model server (no GPU needed).
`task api` and `task web` run the API and the interface alone. The API makes
the token of its approval endpoints itself on its first start
(`data/api-token`, owner-only; `API_TOKEN` in `.env` wins when set).
`task --list` shows every command. A new browser tab first asks which role
you work in. The recruiter adds CVs, asks to invite, move or cancel and
erases a candidate; the hiring manager approves or rejects and so sends the
e-mail. Both upload postings, read the shortlist and the cards, answer a
years check, put a candidate on reserve and change the settings. The top bar
changes the role. A role is not a login: the records say in which role a step
was taken. A candidate can be put on reserve for a job from the card (an
optional note; nothing is sent, the score does not change); the shortlist
leaves reserves out and shows them, or everyone, on request. The
approval queue lists the requests by what is still to be done, the nearest
meeting first, and shows the one picked beside the list: its e-mail, the
steps of its interview and the decision. A new proposal opens in a side
panel. The record audit of the approvals is read in the application: its
findings stand in a band over the queue (only when there are some) and on
the identity store's line of the System page, each leading to its request,
and a violation puts a red dot on the System item of the top bar. The
invitation of an interview cancelled since is marked; 30 days after the
cancellation was sent, the requests of that interview leave the list (not
the records: the record audit and a link still reach them) and can be shown
again from the line that counts them. The list comes 30 requests at a time
from the server (`GET /approvals/page`), which filters and counts it, so the
queue does not read every record; the requests of one interview that stand
together are never cut between two pages.

**Adding CVs.** A CV enters as a file (PDF, PNG or JPEG) and every page is
read by the OCR model, about 17 seconds a page. In the interface the CV pool
page adds several files at once from a side panel: the files are listed
first, and the candidate's details can be typed under each one (they go
with that file only). The pool's table sorts by the time added, size, source
and identity, searches the candidate codes, and erases a candidate after a
confirmation, in the name of the person picked in the top bar. For a folder,
with the API running:

```bash
task cv-import -- path/to/folder              # one line a file, a summary at the end
task cv-import -- path/to/folder --recursive  # the subfolders too (--limit N, --dry-run)
```

It prints no file names (they can be people's names) unless `--show-names`
is given, never the text of a CV, and goes on after a file the API refuses.
It stops when the API cannot be reached, when the pool is full (500 CVs) or
after three answers in a row that the reading model is not available. A file
already in the pool is not added twice. The measurement on real PDFs is in
`eval/results/cv_import.md`. How these steps were
checked in a fresh clone, and what that did not cover, is in
[install-check.md](install-check.md).

Other commands (all through `task`):

```bash
task check:offline          # format, lint, style test and unit tests, no services
task golden                 # check the golden set and show the labelling progress
task eval                   # BM25 and the ranking tool on the dev side (-- --split heldout --final reads the held-out side)
task eval-ablation          # the agent levels, dev side; the report: -- report
task eval-redteam-run       # run the red team's attacks against the assistant
task eval-fairness          # pairs of CVs that differ by one protected line
task eval-judge-human       # the judge against a person's scores (-- report reads files only)
task approvals-audit        # audit the approval records of the identity store
task traces                 # show the traces Phoenix kept (identity-like values hidden)
task follow                 # watch a long run: processes, GPU, the model and the output
```

## Try it with the demo

The demo is two postings (a backend developer and a B2B sales executive) and
17 made-up candidates, each a short story: a strong one, a partial one,
years that fall short, a synonym, a student, a CV padded with a list of
keywords, a line with a birth date, a hidden instruction, the same CV
uploaded twice, a CV that is too long, a Turkish CV, a CV with no dates and a
CV that says a tool was never used. It goes in through the API, so the
identity separation, the length check and the approval steps all run, and it
has databases of its own (`data/demo`), so it never mixes with the pool you
work in.

```bash
task up                  # Ollama, Phoenix and MailDev
task demo-api            # the API of the demo on 127.0.0.1:8001 (a token and a key in .env)
task demo-seed           # in another terminal: two postings, 17 candidates; a second run adds nobody
task demo-check -- --flow   # the expected statuses, the behaviours and one invitation from request to cancel
```

`demo-check` compares 75 judgements with the statuses written by hand before
any model output was seen (68 match; the 7 that differ are listed with
their reasons in `eval/results/demo_check.md`), and walks a
question, an invitation that the other role approves, the e-mail with its
calendar file in MailDev (http://127.0.0.1:1080), a move, a cancel and the
audit. The demo is a regression check and a way to see the flow; it is one
author's judgement on 17 invented CVs, not a measurement, and the interface
tour (`task web:tour`) adds six of its CVs as PDF files, read by the OCR model.

The seed also adds seven postings with no candidates, so that the job site
of the simulation below has more than the two judged ones to show.

## Application simulation (outside the product)

`apply_sim/` is a **simulation, not a part of the CiteHire application**: a
small job site that plays a candidate applying to a posting. It lists the
approved postings of the demo API, shows one like a job site and takes a CV
file with the applicant's name and e-mail after a consent box. It offers no
withdrawal: the hiring team erases a person in the application. It changes
nothing in `src/` or `web/`, imports nothing of the product and keeps its own
database; it only calls `GET /postings` and `POST /cvs/file` of the demo API,
as an outside client would, and holds no token of the application. Every page
says it is a simulation.

The product does know where a CV came from: `POST /cvs/file` takes
`source=recruiter` (the default; a CV a recruiter adds) or
`source=application&posting_id=...&consent=...` (a person applying to an open
posting and the version of the consent text they agreed to, which is what the
simulation sends). The pool page shows the source of each CV, the shortlist
marks the people who applied and can be cut to them, and
`GET /postings/{id}/ranking?applicants_only=true` ranks only them. The same
person applying to two postings stays one CV with two notes.

The product keeps the label of the consent text of each application (the text
itself stays with the site that showed it) and lets a candidate withdraw: the
first note for a posting returns a `withdraw_code` once, and
`POST /applications/withdraw` with that code erases the person (CV, judgements,
identity record, open requests and every note), as an erasure made by the
candidate, with no token and no pseudonym in the reply. An unknown code and a
used one answer the same way (404). The code is 72 bits and is the only
credential of that endpoint; whoever holds it can erase that person.

```bash
task demo-api        # the demo API on 127.0.0.1:8001 (its own databases)
task apply-sim       # the job site on http://127.0.0.1:8004
```

A posting is added in the application, not in the simulation (the people who
use the application, employers and recruiters, write and approve postings
there). For the demo, run the interface against the demo API with
`task web-demo` (the same interface on 127.0.0.1:5173, with `VITE_API_URL`
pointing at the demo API on 8001): on the Job screen paste the posting, let
the model read the requirements, correct them and approve them; the job site
then lists the posting. Without the interface, `task demo-post -- posting.txt`
and `task demo-approve -- ID` do the same from a file.

It speaks Turkish and English (a TR | EN switch; the posting text is shown as
written, not translated) and runs on the loopback only (no rate limit, no bot
protection, no hosting).
The trial and its limits are in `eval/results/apply_sim.md`.

## Modes

- `DATA_MODE=real` (the default) closes every cloud call but one, the reading
  of job postings a person turned on (below). `DATA_MODE=demo` is for
  synthetic data only. `CITEHIRE_CLOUD_PAUSED=1` stops all cloud calls in any
  mode.
- **No CV ever goes to a cloud model.** The application can read a **job
  posting** with a cloud model, off by default: it needs a key of its own,
  kept owner-only in the data folder, and the person turns it on. The posting
  passes the cloud gate and a scan for contacts and named people; when it is
  stopped or the provider fails, the local model reads it.
- The evaluation and the red team call a cloud model too (an OpenAI model as
  the attacker, a Gemini model as the judge), always through
  `src/guardrails/cloud_gate.py`, with generated text, and published job
  postings to compare models, after an identity scan.
- **A fallback model** exists in `eval/` only: it starts when the local server
  does not answer, carries only the fields on the profile's `outside` list and
  generated text, and passes the same scan. The application has no such
  fallback to the cloud.
- **Online interviews** use a Jitsi Meet server of our own (`task jitsi-up`)
  with a signed token for each person, or a place typed by hand. The server is
  for a test machine; where to host it for real is not decided.

## Database

CV text without identity, postings and judgements are in an encrypted SQLite
database (`data/work.db`, SQLCipher). Names, e-mail addresses and phones are in
a second encrypted store, opened only for an approved request. The key is
`IDENTITY_DB_KEY` in `.env`; if it is lost the identities cannot be recovered.
`.env` and the data folder are git-ignored.

The kept judgements carry a stamp: the model name, its pinned digest and
`JUDGEMENT_VERSION` (`src/knowledge/judgement_stamp.py`). A judgement made by
another stamp is not used and is deleted when the file is opened, so a change
of the model or of the rules that read its answers is not hidden behind old
judgements; the pool is then judged again. The version is raised by hand, and
a test (`tests/test_judgement_version.py`) fails when the code a judgement
passes through changes and the version was not raised. It cannot see a rule
added in a file outside that list.
