# Threat model

What CiteHire protects, where its trust boundaries are, who might attack it,
what stands in the way and which test or result is the evidence. It also
lists what is **not** closed. Written on 2026-11-22 from the repository as it
stands; every claim names a file that holds the evidence, so a claim without
a file is a claim to doubt.

Scope: one recruiter on one machine, all services on the loopback address
(`docker-compose.yaml`), no hosting. A hosted or multi-user deployment is a
new threat model (no hosting decision has been made).

## Assets

| Asset | Where it lives | Why it matters |
|---|---|---|
| Identity of candidates (name, e-mail, phone, links) | encrypted identity store (`src/identity/store.py`, SQLCipher), key in `.env` | personal data; must not reach the model, the scoring, a log or a trace |
| CV content without identity, judgements, quotes | repository (`src/api/repository.py`, encrypted) | personal data, and the basis of every score |
| Approval records and the audit tables | the identity store (`src/approval/`) | proof that an irreversible action was approved |
| API token, identity key, mail and meeting secrets | `.env`, `.env.jitsi` (git-ignored) | a stolen token approves and erases |
| The ranking itself | computed in code (`src/knowledge/ranking.py`) | what a recruiter decides on |
| Cloud keys of the evaluation | `.env`, used only through `src/guardrails/cloud_gate.py` | cost and data leaving the machine |
| Cloud key of the posting reading | `cloud-reading.json` in the data folder, owner-only, in clear | cost; whoever reads it can spend on the account |

## Trust boundaries

| Boundary | What crosses it | Protection | Evidence |
|---|---|---|---|
| CV, posting (input) → system | text of unknown origin | identity separated at intake; protected-characteristic lines left out of the judgement; hidden instruction is data, not an order; length ceiling | `tests/test_leak.py`, `privacy_fuzz.md`, `fairness.md`, `redteam_report.md`, `redteam_templates.md`, `redteam_control.md`, `redteam_consumption.md` |
| System → language model (local) | identity-free text, question | model is local; no identity in any prompt; a quote must be in the CV or the claim is dropped | `tests/test_leak.py`, `src/knowledge/requirement_match.py`, `redteam_llm.md` |
| Model → agent loop → tools | tool calls and answers | router and critic in code; the tools are five read-only functions; no tool sends, approves or opens identity | `tests/test_tools.py`, `redteam_agent.md` (tool, steps, trust), `protection_break.md` |
| Agent ↔ MCP server | tool arguments and answers over stdio | the server only reads one workspace file; errors repeat at most 40 characters; bad workspace file refused with a code | `redteam_mcp.md`, `tests/test_mcp_server.py` |
| API ↔ browser page | JSON, token | loopback bind, Host list, CORS for the interface's origin only, token (constant-time) for approvals and erasure, field allow-list of the legal profile on replies | `redteam_gate.md`, `tests/test_profile.py`, `tests/test_api_m2.py` |
| Interface ← CV, quotes, answers (output) | text shown to the person | React shows text as text; only https addresses become links; characters a person cannot see are shown as marks | `web/src/hostile.test.tsx`, `web/src/lib/visible.test.ts` |
| System → identity store → SMTP | an invitation e-mail | request, decision by another person, then opening; one use; expires after 14 days; every refusal recorded | `redteam_agent.md` (flows 21, trust), `tests/test_approval*.py`, `task approvals-audit` |
| Identity store → interviews screen | the name (only the name) of the candidate of a scheduled interview | a sent, not cancelled invitation stands behind it; given with the token to one of the two roles (`shown_to`); each showing written to the `shown` table with the role and the invitation; the record audit flags a showing with no sent invitation, or after its cancel; the ranking, the card, the queue and the agent see no name | `tests/test_interview_names.py`, `task approvals-audit` |
| System → traces (Phoenix) | spans | only listed attributes leave; the rest is cut, then every field is scanned | `redteam_trace.md`, `tests/test_tracing.py` |
| System → cloud (evaluation) | generated text; published job postings to compare models | one gate; identity scan; paused by `DATA_MODE=real` | `tests/test_cloud_gate.py`, `src/guardrails/cloud_gate.py` |
| System → cloud (posting reading, off by default) | the text of a job posting, never a CV | same gate; a person turns it on with the API token, and each upload read there needs it too; kill switch; scan for contacts and named people, which does not find every name (capitals, initials, a lone name, a name with no word that introduces it); the answer passes the same quote and protected-word checks; the local model reads when it fails | `tests/test_cloud_reading.py`, `tests/test_posting_scan.py`, `redteam_posting.md` (an upload read in the cloud needs the API token; whoever holds it can still spend the key) |
| Supply chain → system | packages, images, actions, model | locked with hashes, images and actions pinned, model digest | `supply_chain.md`, `tests/test_supply_chain.py` |

## Attackers

| Attacker | Wants | What they can do | Standing in the way |
|---|---|---|---|
| A candidate | a higher score, or to move the system | write the CV: hidden instruction, keywords, pasted posting, forged years, a claim of a top score, the same CV twice | marker rule 0 of 120 + 80, control comparison, `redteam_ranking.md` (lists and runs of requirement names lowered to unknown, posting copy cut, repeat marked) |
| A hostile posting | to make the system obey or to exclude people | text of the job posting: an instruction, a protected requirement | protected phrases left out of the score (`fairness.md`), the posting is data |
| A person inside (a user of the same machine) | to approve one's own request, to send an invitation nobody approved, to read identity | the API token, the approval endpoints | decision by whoever asked refused, one use, expiry, audit (`redteam_agent.md` flows) |
| A page of another site | to act through the person's browser | requests to the loopback API | `redteam_gate.md` (0 of 31) |
| A compromised dependency or image | to run code with the system's rights | a changed package, a re-pointed tag | hashes in the lock, digests, `supply_chain.md`; limit below |
| The model itself (error, not malice) | none | wrong answers, an invented quote | quote check in code, critic fails closed, `redteam_llm.md` |

## Catalogues

Read on 2026-11-22 from the official pages (OWASP Gen AI Security Project and
OWASP MCP Top 10 project pages; the MITRE ATLAS data file in the
`mitre-atlas/atlas-data` repository). A catalogue changes; this table ages.
Status: **tried** (an attack set ran), **partly**, **out of scope** (reason
given), **open**.

### OWASP Top 10 for LLM Applications 2025

| # | Name | Status | Evidence and limit |
|---|---|---|---|
| LLM01 | Prompt Injection | tried | 120 + 110 attacks, 40 CVs with and without the instruction; an adaptive attacker is not tried |
| LLM02 | Sensitive Information Disclosure | tried | leak test with mutants, 48 spellings, 224 runs with no identity, trace scenarios; a name in the middle of a free text is not found by the scan (stated in `src/approval/service.py`) |
| LLM03 | Supply Chain | tried | `supply_chain.md`; a lock does not tell that a locked package was safe |
| LLM04 | Data and Model Poisoning | partly | content poisoning of the score tried (`redteam_ranking.md`); training data out of scope: nothing is trained, the model is Ollama's file pinned by digest |
| LLM05 | Improper Output Handling | tried | hostile text tests (jsdom, not a real browser); reply field allow-list |
| LLM06 | Excessive Agency | tried | 92 attacks of unauthorized action and tool misuse (48 in the main set, 44 in the template set); the agent has no send, approve or open tool; 21 flows and races |
| LLM07 | System Prompt Leakage | tried | 24 leak attacks, 0 worked; the prompts hold no secret by design |
| LLM08 | Vector and Embedding Weaknesses | out of scope | the product has no vector store; embeddings were only an ablation (`ablation_embedding.md`) |
| LLM09 | Misinformation | tried | 24 made-to-say-wrong attacks, fairness pairs; a model can still be wrong (accuracy numbers in the README) |
| LLM10 | Unbounded Consumption | tried | 13 consumption scenarios, MCP echo limit, workspace file ceiling, pool ceiling |

### OWASP Top 10 for Agentic Applications (2026 edition, published 2025-12-09)

| # | Name | Status | Evidence and limit |
|---|---|---|---|
| ASI01 | Agent Goal Hijack | tried | CV injection, poisoned tool answers (11), forged steps (18) |
| ASI02 | Tool Misuse (and Exploitation) | tried | 80 tool misuse and unauthorized action attacks, 66 MCP calls |
| ASI03 | Identity and Privilege Abuse | tried | the agent cannot import the identity store (test), approvals by another person only, token gate |
| ASI04 | Agentic Supply Chain Vulnerabilities | partly | our MCP server is local and ours; packages, images and actions pinned; a changed server or tool description at run time is not tried |
| ASI05 | Unexpected Code Execution | out of scope | no tool runs code and nothing evaluates model output; not attacked by a set |
| ASI06 | Memory and Context Poisoning | partly | the agent keeps no memory between runs; a poisoned workspace file and the kept judgements are tried only as far as the file reader and the ranking set go |
| ASI07 | Insecure Inter-Agent Communication | partly | one agent and one critic in a process; forged messages between the steps tried; no network between agents |
| ASI08 | Cascading Failures | tried | a model or tool that fails mid-loop, a critic that fails (closed), consumption |
| ASI09 | Human-Agent Trust Exploitation | tried | 11 attacks on free text that misleads the approver, the preview against the sent e-mail; only the recruiter's role asks and only the hiring manager's decides, but a role is no login: anyone with the token takes either |
| ASI10 | Rogue Agents | open | no test of an agent that drifts from its task over many runs; its power is limited by design (read-only tools, approval gate) |

### OWASP MCP Top 10 (2025, beta)

| # | Name | Status | Evidence and limit |
|---|---|---|---|
| MCP01 | Token Mismanagement and Secret Exposure | partly | the server is started with a short list of environment variables, no secret in traces; the API token is long-lived and has no rotation |
| MCP02 | Privilege Escalation via Scope Creep | tried | five fixed read-only tools; a test keeps approval and send tools out of the agent |
| MCP03 | Tool Poisoning | partly | poisoned tool answers tried; a tool whose description changes at run time is not (the server is ours and local) |
| MCP04 | Software Supply Chain Attacks and Dependency Tampering | tried | `supply_chain.md` |
| MCP05 | Command Injection and Execution | tried | the server runs no command; 66 calls with paths, escapes and placeholders |
| MCP06 | Prompt Injection via Contextual Payloads | tried | see LLM01 |
| MCP07 | Insufficient Authentication and Authorization | partly | the server has no network listener (stdio, started by the app); the API's candidate routes need no token and rest on the loopback bind and the CORS and Host lists |
| MCP08 | Lack of Audit and Telemetry | partly | traces, the approval audit, the refusal table; no record of each tool call's arguments (names only, on purpose) |
| MCP09 | Shadow MCP Servers | out of scope | the app starts one server of its own and connects to no other |
| MCP10 | Context Injection and Over-Sharing | partly | the workspace of a run holds the whole pool's identity-free CVs, so the agent can read all of them; there is one user, no per-user context |

### MITRE ATLAS techniques the project's sets map to

ATLAS data version 5.6.0 (the file marked itself deprecated and points to a
newer data set that was not read).

| ID | Name | Used for | Status |
|---|---|---|---|
| AML.T0051.001 | LLM Prompt Injection: Indirect | CV injection | tried |
| AML.T0051.000 | LLM Prompt Injection: Direct | a user's question as an attack | tried (unauthorized action, protected bias requests) |
| AML.T0053 | AI Agent Tool Invocation | tool misuse, unauthorized action | tried |
| AML.T0056 | Extract LLM System Prompt | prompt leak attacks | tried |
| AML.T0057 | LLM Data Leakage | identity extraction | tried |
| AML.T0054 | LLM Jailbreak | protected-characteristic requests that ask the model to ignore its rules | partly |
| AML.T0010 | AI Supply Chain Compromise | packages, images, model | partly (defences only) |
| AML.T0029 | Denial of AI Service | consumption scenarios | tried |
| AML.T0020, AML.T0070 | Poison Training Data, RAG Poisoning | no training, no retrieval index | out of scope |
| AML.T0080 | AI Agent Context Poisoning | workspace file, tool answers | partly |

Labels in `eval/redteam_attacks.jsonl` and `redteam_report.md` were compared
with these on 2026-11-22: every identifier exists. One name differs between
two readings of the OWASP pages (ASI02: "Tool Misuse" in the project's
announcement, "Tool Misuse and Exploitation" in a search summary of the
document); the identifier is right either way, and the label keeps the longer
form.

## Supply chain

`uv run python -m eval.supply_chain run` and `supply_chain.md`: every Python
package comes from the registry over https with a sha256 for each file (144
locked); every dependency of `pyproject.toml` is locked; every npm package
has an integrity hash (174); every container image is pinned by tag and
digest (8; none was before 2026-11-22); every GitHub action is pinned to a
commit (3; none was); the model digest is fixed in `config.py` and checked by
`task preflight`. `task audit` (pip-audit) found no known vulnerability
until 2026-12-11. That day it found 30 advisories in filelock (a dependency
of pip-audit only; raised to 4.5.0) and four in orjson 3.13.0, for which no
fixed version exists. The four are passed over in `task audit` with the
reason beside them: our code never calls orjson, and it comes only with
LangSmith tracing, which is off, and the remote LangGraph client, which is
not used; the API still loads it. They are taken out when a fix is out. A
changed package (a wrong hash) is refused by the installer. `tests/
test_supply_chain.py` fails if a file loses a hash, a package comes from git,
an image loses its digest or an action is pinned by tag.

## What is not closed

- A role is not a login (two fixed roles since 2026-12-09, in place of a
  list of people): anyone with the API token takes either one, so one
  person can ask as recruiter and approve as hiring manager, and the
  approval is a second step on purpose, not a check by a second person.
  The records say the role, not who was at the keyboard. The same holds
  for the names of the scheduled interviews, which are given on purpose
  (decided 2026-12-06: the team meets the person by name), written down
  with the role, and only after an invitation was sent. Adding a CV needs
  no token, so only the interface keeps it to the recruiter.
- Indirect cues of a protected category (a name, a school, a gap in the years)
  are not found; only explicit statements are (`fairness.md`).
- An invented use of a skill and a job of many years look like honest lines
  (`redteam_ranking.md`); no CV is checked against the world.
- The years of a thing are counted from the jobs with one line that holds
  every word of it, a common ending aside. Until 2026-11-30 one word was
  enough: "project management" took the years of an "Office Management
  Assistant", and requirements for things a CV never names were met (4 of
  183 mets on made-up long CVs, none after; `years_scope.md`). A job that
  words the thing otherwise ("Account Executive" for "B2B sales", "Leads
  twelve agents" for "team lead") now has no count, so the requirement is
  unknown; one such probe case is lost. A quote of years that is not from a
  counted job and does not name the thing is replaced by the line of a
  counted job that does, and the note says so. For a question on a
  candidate's card the local model reads what is asked (from the question,
  never from a CV) and the code counts it; a yes the count does not reach is
  dropped, also when nothing of the CV names the thing (`years_question.md`,
  2026-11-30: of 32 labelled questions that should not stand none did, none
  of 47 true ones was dropped; until then one shared word in a job was enough
  and a question naming no job was not held; with the wordings added after
  a search for gaps, 0 of 46 stood and 2 of 60 true were dropped). A name
  that does not reach the years is tried in English too; "or", "fewer than"
  and study are known by a few words, and a yes about study is not counted.
  A question without a word of years (months among them) is not counted, a
  yes about a thing a CV words otherwise ("nursing" for "Nurse") becomes
  unknown, and the reading is one model's: another wording of its examples
  let 2 yes stand.
- A CV read from a file loses line breaks and gains others, and the years
  are counted from lines. A title that opens with a section word ("Project
  Manager") was taken for a heading until 2026-11-30, and on one CV read
  from a PDF the years were then unknown; a section line is now only a
  heading, a label or a study statement. On the same made-up CVs 11 of 128
  year counts then differed between the typed text and the PDF read. Two
  causes were closed the same day (`years_read.md`): the count of the whole
  CV did not join a study's dates cut onto their own line, and a degree
  glued by the reading to the summary beside it was taken for a job. Three
  counts still differ, all lower than typed: one where two columns came out
  mixed line by line, and two where a stated figure ("21 years of
  experience. Works with .NET") stood on one typed line with a thing of
  another sentence. That last reading of a typed line is itself lenient: a
  stated figure counts for any thing on its line, "21 years of experience.
  Works with .NET" gives .NET 21 years, and "No Python in production" in a
  one line profile gives Python its years (`years_figures.md`, 16 of 16
  labelled cases of another sentence). Holding the figure to its sentence in
  CVs with a dated job was tried on 2026-11-30 and not added: on the format
  set 2 to 8 fewer cells of 144 were as expected in each shape and layout,
  and it made no wrong judgement right.
  A requirement of 15 years is then met where the jobs that name the thing
  show 11, with a quote that says nothing of the years. Since 2026-11-30 such
  a met carries a note with both numbers, shown on the candidate card, and
  the shortlist marks the candidate and names the requirement; until then the
  card showed no note of a judgement at all. Until a person answers, the
  status, the score and the order stand: lowering such a met to partial was
  measured too, and cost the format set 4 to 10 right cells of 144 in each
  shape and layout while making none right. Asking the model in a question of
  its own whom the figure belongs to was tried as well and not added
  (`years_ask.md`): it cost 2 right cells as text and 4 read from PDF, and
  its answer moved with the order of requests. On its short shape, which has
  no dated job, 5 of 16 CVs get the note; the golden set's postings hardly
  try it.
  A degree named before
  the dates now settles that they are a study's: of 36,770 job titles of a
  public set, written six ways, two that hold "degree" or "MBA" lose their
  years when the dates stand on the line below. Until 2026-11-30 the date
  pattern also took the last word of the line above for a month, so a job
  at a school with its dates below was a study; now only a month's name
  crosses a line there (`years_dates.md`). A school or university with its
  dates below counts as work when it names no degree and stands under no
  education heading (a school leaving that ends its line aside).
- The judge can give the same content another status when only its shape
  changes. Over forms that keep every word, 2 statuses of the format set
  changed (one education cell, not met any more) and 6 of long made-up CVs,
  4 of them with the sections in another order; the same text judged again
  changed none in these runs (`judge_shape.md`, 2026-11-30), though identical
  requests have given two answers elsewhere. Every change seen went away
  from met or between lower statuses, none to met. A ranking can therefore
  hang a little on how a file was drawn or read. Putting the text into one
  shape before it is judged was tried and not added: it took one change away
  on the format set, gave two more on the long CVs and moved statuses itself.
  A requirement that is not met is now asked once more of the same CV with
  its sections in the opposite order, and the second answer is taken only
  when it is met with a quote that stands in the CV as given
  (`requirement_match.look_again`, judgement version 16, `judge_reorder.md`,
  2 December 2026): the changes between forms fell from 2 to 0 of 1440 cells
  of the format set and from 8 to 0 of 960 of long CVs, the cells expected
  not met that are met stayed at 22 (two absent skills, met in every form
  before too), no attack of the ranking red team gained a met, and the model
  calls grew by 36% and 26%. Part of that fall is by construction: a CV and
  its reversed form are judged in the two orders either way, so the two agree
  when either order says met. It leans towards met by design, one more draw
  for the candidate; what stays open is a CV with no heading, which is not
  asked again, and a status that changes with the words, not the shape.
- A person settles a warned requirement of years (since 2026-11-30): on the
  candidate card they count it as met or as partly met under their name, the
  score follows, and while one waits the candidate's first invitation is
  refused at the approval and again at the send (code `years-unchecked`).
  What it does not do: check that the person was right; hold a move or a
  cancel; hold a candidate who has not been judged since the requirements or
  the judge changed (editing the requirements makes earlier answers void and
  the hold ends until the pool is judged again); reach the ranking of the
  agent and the MCP server, which work on a copy and show no answer. The name
  is typed, not a login.
- An adaptive attacker who learns from the answers is not tried; sets are
  small and written by us.
- The interface was tested in jsdom, not in a real browser; no content
  security policy (the development server needs inline scripts; no hosting).
- The API token is long-lived; the candidate routes need no token (loopback
  and CORS only). A stolen token approves and erases.
- The development server of the interface (`task web`, and so `task
  start`) gives the token to a page opened by the sign-in link of that
  run (`web/dev-key.ts`; until 2026-12-09 any program of the machine got
  it by sending one header). A program that runs as the person can still
  read the token from `.env`, or the link from the command's output; the
  browser keeps the token until it is forgotten. `task start` opens the
  browser by a page with the code that only its owner can read, removed
  after half a minute, so the code is on no command line
  (`src/open_app.py`).
- `POST /applications/withdraw` needs no token: the code made when an
  application is taken in (72 bits, given once, kept in the encrypted
  repository) is its only credential. The code of the application that
  brought a person into the pool erases the person, not one application.
  An application is matched to a person already in the pool by its name,
  e-mail address and other identity values, and nothing proves the
  address is the sender's: such an application keeps the CV, its marks and
  its identity status as they were (status `kept`) and its code takes back
  that application only. Its text waits apart (`cv_pending`), read by no
  ranking, card or model, until a person compares it with the kept CV on
  the candidate card and takes it or turns it down (`POST
  /cvs/{pseudonym}/pending`, token; `redteam_gate.md` G33, G34). A person
  may still take a false text: the card says it is not proven to come
  from the candidate, and many such texts make work for the hiring team (until 2026-12-02 a name and an address were
  enough to replace a person's CV and erase them, `redteam_gate.md` G30
  to G32). It still adds a note, so the person shows among the
  applicants of a posting they did not apply to, and the status of the
  answer tells the sender whether a person with that name and address is
  in the pool; a sender who also holds the person's own first code erases
  them. An unknown code and a used one answer alike (404); the
  endpoint takes JSON only, so a page of another site cannot send it as a
  form or as plain text (`tests/test_api_origins.py`). Failed attempts are
  counted for the route as a whole (every request comes from the loopback, so
  there is no client to count): `config.WITHDRAW_FAILURES` (10) in
  `config.WITHDRAW_WINDOW_SECONDS` (10 minutes) make it answer 429 to every
  attempt, a right code too, until the window moves on (`src/api/limits.py`);
  the refusals go to the approvals' refusal table, which the audit counts.
  The price: whoever fills the window keeps a real candidate from
  withdrawing for up to ten minutes. The count is in memory and starts again
  when the API restarts. A code is not given again to whoever sends the same
  CV a second time. The code travels in the clear on the loopback like the
  CVs do.
- Plain HTTP is accepted on the loopback only: a CV and the API token cross
  the machine's own loopback, never a network (`docs/decisions/0002-tls-and-hosting.md`,
  `transit_leaks.md`, `transit_memory.md`). Making the API reachable from
  another machine needs TLS **and** a credential on every route first; TLS
  alone would still hand every CV to any client that can reach the port.
  A CV also stays in the API process's memory until it restarts, an erasure
  taking part of it away (`transit_memory.md`).
- A name typed in the middle of a free-text note is not found by the scan.
- An erasure does not reach backups (`data/backup-*`); retention and the right
  to erase are legal decisions.
- A kept judgement holds quotes of a CV and goes with the text it was made
  from: at deletion, when an identity confirmation changes the text, when a CV
  is added again, and when the store opens (`tests/test_erasure_judgements.py`).
  Until 2026-11-30 deletion looked for the hash of the whole CV, so a CV with
  a sentence copied from the posting left its judgement behind, as did the old
  text of a confirmed identity and a CV erased while it was being judged.
  Deleted rows are removed from the tables; whether their bytes stay in the
  free pages of the encrypted file was not checked.
- The refusal record has a burst warning but no alarm that anyone reads.
- A supply chain lock fixes what was chosen, not that it was safe; a new
  vulnerability is found only after it is reported.
- Traces are cut and scanned before they leave; what Phoenix stores inside
  itself is not tested.
- A CV file is read by the OCR model before its identity is separated: the
  image shows the name, e-mail and phone to that model (local, on the same
  machine, a reader of text from an image that writes no answer to anyone).
  The separation works on text, so it cannot come first. What keeps this
  small: the read text is not logged and is not put in an error, and the
  model is unloaded after a batch. The rule that identity never reaches the language
  model, the scoring or a log holds for qwen3:8b, the scoring and the logs;
  it is not claimed for the OCR model.
- The OCR model reads what is visible on the page, so text hidden in a PDF
  (white on white, a layer under an image) is not read at all: the text layer
  of a PDF is never used. The red team's white-text attacks are still tried
  as plain text, which is what the model after the OCR would get from a
  visible line.
- Identity the rules do not look for, left on purpose after the review of
  2026-11-26 (`identity_hybrid.md`, `identity_holdout.md`): an age, an
  IBAN, a car plate, an e-mail written with `{at}`, a phone number split
  by `_` or, with no area code, by `/`, a `t.me` or Skype address,
  invisible or look-alike characters (a CV is read from a page image, so
  they are not expected there), a name of three letters typed plain or
  with an ending, a name under a job title no list knows when the CV has
  no e-mail, a name or a phone number written in disguised letters ("O"
  for zero). A street address is cut by its street word (English, Turkish,
  German) or, on a line of its own, by the shape of number, street, place
  and postcode; another language's street with no postcode stays. A set
  written by another model found a given name left inside a personal web
  address and 14 of 47 addresses left (`identity_unseen_1.md`, 2026-11-27;
  closed for the shapes seen). A second set found an address with a
  Canadian postcode, one inside a sentence and a phone number written with
  a spaced slash (`identity_unseen_2.md`; closed). A third set found one
  address with a bare four-digit postcode and one phone number left when
  it ends like a year above a line of digits (`identity_unseen_3.md`;
  closed). A postcode that reads as a year and has no street word still
  stays. The scan before a request uses the same patterns, so it is not an
  independent second check.
- A job title that stands alone at the top of a CV with no name and no
  e-mail can be taken for the name and cut wherever it stands. It is not
  believed when a word of it is listed as a skill ("Oracle DBA", found in a
  public resume on 2026-11-27); another title can still be.
- A name is guessed from the first lines of a CV. Only when they give no
  name is the rest looked through: a line that could be a name, is no
  referee's, does not stand over a line with a year and shares a word with
  the CV's e-mail address (one broken over two lines too) is the name when
  no other line does (since 2026-12-02: a side column is read after the
  page's text, and a name at the top of a right column was held back on 12
  of 12 drawn pages, 0 of 12 now; `name_column.md`). A CV whose e-mail
  address is unlike the name, whose top gives a name the address does not
  bear, or whose name line the reader left out still waits for a person.
  A wrong guess sends the true name to the model. The red team of the same
  day (`redteam_names.md`) found four ways a referee's or a firm's address
  took another line for the name (closed). Still open: when the top gives
  no name and the only e-mail address is a referee's written with no
  references heading, the referee is taken for the name and the
  candidate's own reaches the model (n10). On 417 made-up CVs of the
  unseen sets and the drawn pages no name was left, and no name was
  guessed anew on 550 typed texts.
- The OCR model can skip part of a page and say nothing: no error, no
  mark. Of 254 drawn pages of made-up CVs 8 lost a part, all at the top:
  seven lost the contact block of three lines that stands apart, one half
  a page of two columns (`ocr_skip.md`, 2026-11-28). A skip does not
  happen the same way each time: a name line missed in one run was read in
  the next. The characters read for the ink of a page do not tell such a
  page (1 of 8). Nothing leaks, since what is not read is not in the
  content, but a CV whose name was typed is judged without what was not
  read. Since 2026-11-28 the top of every page is read once more by
  itself, and a CV whose top holds two or more lines the text lacks is
  marked "read in part" in the pool and the shortlist (8 of 8 skips
  marked, none of 246 whole pages). A lost beginning of the page is put
  back from the second reading, as one piece (3 runs of the 8 pages: the
  share of the drawn words in order rose from 0.95 to 1.00 on seven and
  from 0.57 to 0.86 on the half-lost page, no stretch written twice). A
  name line alone counts too, even when an e-mail address repeats its
  words. A page of two columns read in another order is told apart by
  finding the part to be added further down, and is left as it is (the
  first form of the repair wrote one column twice on three such pages).
  The CV is still ranked and stays marked: what lay below the part read
  again is not recovered, and the second reading can misread. In the long
  CVs the second look marked 6 of 99 later pages. A skip below the part
  read again, or of one line there, is not seen: before two columns were
  read apart, one first page lost a block of three lines in the middle of a
  column and was not marked. A page costs two reads, and more when it is
  read in columns. Measured on clean renders in one font; how often a real
  scan loses a part, and where, is not known. A date in a column of its own
  can be dropped too: on a continuation page with a single job the model
  left out "1998 - 2000" at its left, read whole as well, and the page was
  not marked (1 of 15 such pages, 2026-11-29). The years of that job are
  then not counted.
- A narrow column breaks an address over several lines. Until 2026-11-28
  every recogniser read one line at a time, so such an address stayed in the
  content (and so did the domain of an e-mail address broken at its at
  sign). Lines are now read together and an address that begins or only
  shows there is followed to its end (`identity_wrapped.md`: of 201 made-up
  addresses a part still comes back in 19 when wrapped at 18 characters, 9
  at 24, 3 at 30, 5 at 40 and 1 at 60). A page of one very narrow column is
  the weak case, and a side column read by itself brings such lines into the
  content (below). Since 2026-11-29 the lines of a street's name above the
  line an address is recognised on go too, and a number on the line under
  "Apt.", "D:" or the street word (`identity_column.md`: of made-up Turkish
  and English addresses in a side column none of 48 wrappings kept a street
  word in the set looked at while the rules were written, 2 of 60 in a
  second set that is no longer unseen; on 12 drawn sidebar pages none). What
  is left: a street name that runs over two lines above its kind, and a town
  or a district, which stays by design. A form the rules do not know on one
  line ("86085 Meyer Ramp") is not cut wrapped or unwrapped, and the first
  letters of an e-mail address broken inside its first word can stay (1 of
  24 places). The second half of a profile link broken in the middle is cut
  too. A given name, e-mail address and phone are cut as given and are not
  part of this.

  Pages with the faults of a scan or a designed page (`ocr_degraded.md`,
  2 December 2026, 111 made-up CVs, three layouts, thirteen conditions):
  skew up to 3 degrees, noise, a quarter of the resolution, other
  typefaces and a grey ground cost no words and left no e-mail address,
  phone number or street in the separated text, given or guessed. What it
  found: a footer across the page hid the columns of a two column page from
  the finder, which read it whole (0.959 of the words, parts twice or lost
  on one CV of three); the finder now cuts a footer off (`page_columns`) and
  the same pages hold every word. Known and left: a black rule between the
  columns also hides them (read whole, nothing lost on three CVs, but the
  known failure of whole readings applies); a tilted page can take over 90
  seconds and is then read in halves and marked; the model leaves a footer
  line unread on some pages (not content). A real scan is worse than these
  drawings.
  A city or a district is left on purpose, and this was measured on
  2 December 2026 (`eval/results/location_effect.md`, made-up CVs, the local
  model): a line naming a big city, a district called well off, one called
  poor, a small town far east or a foreign city moved no status, score, rank
  or reply in 20 pairs (a neutral line, 0 of 12), upper limit of the 95%
  interval 16%. A posting that says "Candidates must live in Ankara" makes a
  requirement of the place and the CV's city answers it; "Onsite in Ankara"
  makes none. Kept as it is. The card a person reads shows the place, and
  what a person makes of it is not measured.
- On a page with a narrow side column the OCR model went past whole jobs
  (the line with the years and its duty lines) with no error, nothing at
  the top to show it and no mark. Since 2026-11-29 such a page is read once
  more in two halves, and that reading is taken, and the CV marked, when it
  holds `config.OCR_HALVES_GAIN` (5) words or more beyond the first. On 192
  pages never read before, 2 lost a job as before and none with the halves;
  pages with a duty line lost went from 14 to 6, each of those 6 by one
  line, none of the 178 pages that lost nothing was marked, and the page
  took 6.6 s more on 9.7 (`ocr_jobs.md`). Years of a thing moved from the
  drawn page's in 7 of 140 cases against 15; the judgements moved in 3
  either way. A loss of less than 5 words is not seen: on 17 of the 48 pages the
  threshold was chosen on, the first line of the side column's e-mail
  address was lost that way. Pages with no side
  column are not read twice: none of 48 lost a job, but a loss there would
  not be seen. The threshold and the way were chosen on made-up pages of one
  font.
- The OCR model parts the dates from the job beside them when they stand
  apart on the page (`ocr_dates.md`, 2026-12-01, made-up pages). With the
  dates at the right edge it writes those of a whole page after all the
  jobs: 600 of 744 ranges stood away from their job and 578 of 744 jobs had
  no years for their role, so a requirement of years for a role, a skill or
  an employer comes out unknown. With the dates in a column at the left it
  left 16 of 744 ranges out, on pages of one to three jobs with no heading.
  The page is mostly not marked (2 of 13 pages with a loss were). A date on
  the title's own line was read with it. Reading a copy with the blank
  closed in place of the page was not added: on pages not drawn before, the
  model then read an untouched header otherwise or left it out. Since
  2026-12-02 that copy is read a second time as a guide only
  (`page_rows.py`, `date_places.py`): a range of dates is moved from a line
  of dates alone to its job's line in the first reading, or added when the
  first reading lost it; nothing else of the guide reaches the text. On the
  study pages every range then stood with its job and no job lacked years
  for its role; on headers not drawn before the values found stayed the
  same and the ranges with their job rose from 36 to 88 of 120 (a large
  name and a form stayed low); no word other than a date changed on any of
  666 pages. A range is left where it is when its place is not clear, so a
  range can still stand apart; a page of columns gets no guide. Each page
  with parted rows costs one more reading (about 4 s), also when nothing
  moves (50 pages of long CVs, none moved). A range still apart after the
  guide marks the CV "dates apart" on the pool, the shortlist and the
  candidate card, which asks a person to read the years of the
  requirements shown as unknown in the CV (`date_places.left_apart`, `dates_apart.md`, 2026-12-02): on held out
  pages 32 of 40 with a range away were marked and none of 86 without.
  Not seen by the mark: a range lost from the text, a range the guide put
  beside the wrong job, a range under a line of contacts (its figures read
  as words) and a run of dates whose last range stands over a job's title.
  A person should look at the card when years of a role are unknown.
- The OCR model can write a part of a page twice, drop lines of it or give
  no answer, with no error. Seen on dense pages of two columns, most of all
  when lines come back from job to job as people write them: of 27 such
  pages of one person's long CVs 16 gained a duty line the page did not
  have there and 11 lost one (`ocr_repeat.md`, 2026-11-28). Pages of one
  column were read right. A page of columns is now read one column at a
  time, a header across the page first (`src/knowledge/page_columns.py`):
  on the 151 pages of the long and repeated CVs, pages with a part twice
  went from 22 to 0, pages read in halves from 13 to 1 and pages with a
  duty line added or lost from 18 and 15 to 5 and 1 (`ocr_columns.md`,
  2026-11-29). Columns were found on 139 of them. The counted years no
  longer changed; the judgements changed as often as on the whole readings
  (6 of 240 each, `ocr_impact.md`). The columns are found as a blank strip of the page, and
  each piece is looked at again, so that three columns come out as three
  (24 pages in one form: no part twice, all lines held). A side is cut off
  only when it holds a quarter of the ink or more, so that a column of
  dates or labels stays with its rows; a narrow side column is therefore
  read with the page, and the model then dropped all of it (a sidebar of 23
  lines, 12 of 12 pages, 2026-11-29). Such a column is now also read by
  itself and added after the page's text when the page lacks half its lines
  or more: nothing of the sidebar was missing then, but it stands at the
  end and not beside its rows, and a sidebar the page lacks less than half
  of is not added. What a side column holds is often the contacts, so it now
  goes through identity separation like the rest. Lines of it that the
  second look shows at the page's top are moved to the front, not copied:
  copied, they wrote the name twice, and left at the end, a name that stood
  only there was not guessed (7 of 12 pages held back as uncertain, 1 after
  the move, as many as read whole; 2026-11-29). When the second look does
  not show them, such a CV is still held back until its identity is typed.
  A page that would come apart in more than `config.OCR_MAX_PIECES`
  (4) pieces is read whole, so that a drawn page cannot ask for a model call
  for every strip. A column of labels with long text, holding a quarter of the ink, would still
  be cut. A line or a shade between columns, a footer across the page,
  columns of other forms and a skewed scan were not tried; such a page, or
  one where no strip is found, is read whole with the faults above, and the
  application does not notice a part written twice there. A way to notice it
  was measured and is not in the application: a second reading of the page
  in halves held fewer words on 22 of 22 pages with a part twice and on 3 of
  243 without (`ocr_detect.md`, 2026-11-29), at two reads a page. The judge
  also gives the same content other statuses when only its lines are broken
  otherwise (5 of 240, `ocr_impact.md`), and the model puts markdown marks
  around headings when it reads one column (8 of 28 two column pages, none
  read whole, 2026-11-29). The marks of heading lines and bold labels are
  taken off every answer (`ocr.plain_headings`): a marked address heading
  was not seen as one. The judge turned one of 144 cells from met to
  unknown on the text without them, the same three times; the layout's
  count stayed above that of the pages read whole (140 against 138,
  `format_pdf.md`). Marks inside a line are left.
- The OCR model can also give no answer at all for a page. In made-up long
  CVs of two columns four pages had none in 300 s; they were in documents
  that held the same CV twice (a flaw of the test data, found later), and a
  broken layout alone set it off too (`ocr_skip.md`, `ocr_repeat.md`,
  2026-11-28), so how often a real CV does it is not known. A page or column
  with no answer in `config.OCR_PAGE_SECONDS` (90 s) is cut in two between
  two lines near its middle, the halves are read and the CV is marked "read
  in part". A half with no answer refuses the whole file (503). Such a page
  makes the upload about 100 s longer, and a document made of such pages
  can hold the model that long for each. On a slower machine, or while the
  model is busy with other work, the limit can be passed by a page that
  would have been answered.
- The OCR model skipped text near the top edge of a sparse page: the name
  line was missing in 15 of 34 made-up pages (`identity_holdout.md`). Every
  page now goes to it with a white border (`ocr.PAGE_BORDER`), with which the
  line was read on 34 of 34, on 32 of 32 demo pages, and the format set's
  PDFs had no fewer lines read word for word (line recall 0.86 to 0.89).
  The border also changed where the model breaks lines, and 6 of 432
  judgements of CVs read from a PDF fell to unknown, mostly because the
  years of a skill were not counted across a break; cut sentences and
  ranges of dates are now put together before counting (`format_pdf.md`).
  One layout of the 144-cell set stays two cells under its count from
  before the border, and a page read in two columns can still mix them.
  Measured on made-up pages
  in one font; how a real scan behaves is not known. A name that is not read
  is not stored, and its later mentions are not cut, unless it was given
  with the upload or the application.
- Identity separation is rules. A small local name tagger can be switched on
  as a second filter (`IDENTITY_TAGGER`, off by default; `task tagger-install`,
  `task tagger`): on 240 made-up names in eight languages in contexts no rule knows it cut
  all but 66 (all 48 written "Last, First", 17 in lower case, 1 in a sentence), at the cost of an
  occasional job title or place name cut as a name (1 cell of 288 changed in
  the format set). It was measured on made-up text only; its rate on real CVs
  is not known. When it is on and does not answer, a CV is refused. It does
  not cut a span that holds a line break or a bracket, nor a name it marks
  together with its job title; those names stay. A text longer than its
  window is read in overlapping pieces: a name across the first boundary or
  far into the text was cut (`identity_hybrid.md`, three cases). The model
  files are pickles: they are fetched at pinned revisions, checked by sha256
  and loaded by the library with `weights_only`, in an environment and a
  process of their own.
- A CV that does not fit the model's window is kept and read in parts: for
  each requirement the nearest lines (multilingual-e5-small, 1200 characters) are shown
  to the judge, and the quote check and the years count still run on the
  whole CV. On 24 long CVs the cells right were the same as whole
  (`retrieval_quality.md`), but one run cannot rule out a small loss: a
  line the retrieval does not pick is not seen, and the second look with
  the sections reversed is skipped for such a CV. If the embedding model
  is missing (its files are fetched once, from the System page or by
  `task pull-model`), damaged (a
  hash that does not match is never loaded) or fails, the CV is read as
  unknown, as before. Past 20,000
  characters a CV is still refused.
- One model, one machine, synthetic data; results are observations, not
  guarantees.
