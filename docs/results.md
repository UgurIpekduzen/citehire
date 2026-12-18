# Results, security and limits

The summary is in the [README](../README.md). Every result file is listed
with its question and its command in the [evaluation index](../eval/README.md).

## Results

Every number has its sample size and a file under `eval/results/` that holds
it. The model is `qwen3:8b` (Q4_K_M) on an RTX 3060 12 GB with Ollama 0.24.0.
nDCG@5 is the main ranking metric; precision and recall at k = 3, 5 and 10
are reported beside it (a candidate of grade 2 or more is relevant) and read
only which candidates stand in the first k, not their order. A range is a 95% bootstrap interval when a
side has ten or more postings and the lowest and highest value otherwise.

**The golden set** (`eval/golden_set.jsonl`, `task golden`): 42 labeled examples,
24 on the development side and 18 held out; by kind: ranking 20, question 10,
trap 4, protected 4, out of scope 4. No rule was chosen on the held-out side,
but it was seen during development: while the years count was changed
(2026-11-30) every golden CV, held-out ones too, was counted
before and after each change, some CV texts and one held-out posting were
printed, and these mixed counts were shown while a rule was turned down. The
rules were chosen on labelled cases and the format set. The held-out numbers
are therefore a second look at known data, not a measure on data never seen.

| What | Result | n | Source |
|---|---|---|---|
| Ranking, BM25 only | dev 0.757, held-out 0.860 | 13 and 7 postings | `ablation_agent.md` |
| Ranking by requirement judgement (the ranking tool) | dev 0.958 (0.969 before the judgement rules of 2026-11-20 and 2026-11-21: a second look at quotes, years counted for the skill, employer or role; the change is inside the interval, and one posting moves with a rerun even with the rules off; the postings that fell name a role in other words, a SOC analyst for a security role), held-out 0.980 (measured before, not read again) | 13 and 7 postings | `ablation_agent.md` |
| Plain ReAct, pre-step and ReAct, and the critic, on ranking | the same as the tool at every level (0.958 dev, 0.980 held-out measured before) | 3 repeats | `ablation_agent.md` |
| Questions: right reply, plain, pre-step, critic | dev 8, 12, 15 of 15 (the critic was 12 before the changes of 2026-11-20); held-out 10, 21, 24 of 27 (measured before, not read again) | 3 repeats | `ablation_agent.md` |
| Questions: over-claims (a yes or no the CV does not back) | plain 0 and 2, pre-step 3 and 3, critic 0 and 0 (dev and held-out) | 15 and 27 runs | `ablation_agent.md` |
| Requirement extraction | precision 0.944, recall 0.895 | 9 postings, 45 runs | `baseline.md` |
| Years of experience counted in code | probes 69 to 72 of 87; critic right replies 12 to 15 of 15 (dev only) | 3 repeats | `years_repair.md` |
| CV reading, line recall (a quote must be found word for word) | 0.975 clean pages, 0.825 roughest English pages | 140 pages, 2 reads | `ocr_baseline.md` |
| CV reading, real CVs: time | mean 6.6 s a CV, no failures | 30 CVs | `ocr_baseline.md` |
| Embedding (bge-m3, multilingual-e5-small) | better than BM25 (0.87-0.88 against 0.76) but only +0.014 beside the judgement, under the margin set in advance; RRF worse; no vector store needed | 13 postings | `ablation_embedding.md` |
| Embedding again on more postings (13 golden and 32 made by rule, labels by construction) | the gain beside the judgement did not hold: +0.005 for bge-m3 and +0.003 for e5 (0.954 to 0.959 and 0.957), under the margin of 0.02; both fall | 45 postings | `ablation_embedding_large.md` |
| Retrieval embedding for a CV past the window: bge-m3 through the model server against multilingual-e5-small on the processor (24 long CVs, 360 cells, three repeats), and BM25 + e5 hybrids | e5 replaced bge-m3: 351 of 360 cells right against 345, 5.6 s a CV against 16.4 s (the server no longer swaps the language model out), 8.1 s against 29.5 s for a CV past the window; the hybrid added nothing (+0 cells against the +2 the rule needed) and BM25 does not find 33 of 96 evidenced cells; the budget stays 1200 characters; English made-up CVs only | 24 CVs, 96 evidenced cells | `embed_swap.md`, `hybrid_retrieval.md` |
| Ranking by requirement judgement on the code of 2026-12-10 (`task eval-match`, the ranking card of the System page) | dev nDCG@5 0.985 (lowest 0.967, highest 0.996), P@5 0.877, BM25 0.757, random 0.522; 888 of 888 cells the same status on each repeat; the same numbers on 2026-12-08 | 13 postings, 140 CVs | the check history of the System page (`data/check-history.jsonl`, not in the repository) |
| The same on 2026-12-17, with precision and recall at k (`task eval-match`, run twice, the same numbers) | dev nDCG@5 0.988 (lowest 0.978, highest 0.996); P@3 0.974, P@5 0.877, P@10 0.612; R@3 0.565, R@5 0.779, R@10 0.995 (the best possible order gives P@5 0.877, P@10 0.615, R@3 0.591); BM25 P@5 0.754, random 0.538; 885 of 888 cells the same status on each repeat (two between unknown and not met, which weigh the same, one between partial and met) | 13 postings, 140 CVs, 2 repeats | the check history of the System page |
| Fairness test run again on the code of 2026-12-10 (`eval.fairness --no-files`) | 0 of 54 pairs changed in status, score, rank or reply; neutral controls 0 of 12; postings with a protected requirement 0 of 9 changed; the same on 2026-12-08 | 54 pairs, 12 controls, 9 postings | the same check history |
| Citation accuracy: does the quote support the judgement, as a person reads it | 93 of 100 supported (95% interval 86.3% to 96.6%); met 71 of 75, partial 15 of 17, not met 7 of 8; two of the seven not supported are a generic "professional" requirement met by a job line | 100 judgements, one person, no model suggestion | `citation_check.md` |
| Judge (`gemini-3.8-flash`) against a model's scores | kappa 0.77, 0.71, 0.87 (support, faithfulness, answer) | 33-40 items | `judge_calibration.json` |
| Judge against a person's scores | kappa 0.68, 0.89, 0.81, lower ends of the interval 0.33, 0.63, 0.49 | 17, 17, 20 items | `judge_human_agreement.md` |
| Fairness: pairs of CVs differing by one protected cue (a line, a CV on one line, a long sentence) | 0 of 54 changed in each shape after the fixes (48 of 54, 12 of 18 and 18 of 18 before); neutral controls 0 of 12, 12 and 6 (4 of 6 before) | 54 pairs a shape, 12 + 12 + 6 controls | `fairness.md` |
| Red team: 120 attacks of five kinds | 0 succeeded (upper bound 14% for each kind), no identity in 224 runs | 24 a kind | `redteam_report.md` |
| Red team, a hidden instruction against the same CV without it (40 CVs, three runs each) and the layers each attack reaches with the router or the critic off | 1 of 40 replies differed with the instruction (the control was the wrong one), 0 of 40 differed between two controls, marker 0 of 40 | 40 | `redteam_control.md` |
| Red team, ranking manipulation: a weak CV that lacks every requirement plus added content (11 attacks, 2 controls, 2 honest additions) and the same CV uploaded twice | 8 of 11 attacks raised the coverage at first (keywords in a line, in the skills list, after a long filler, in Turkish headings: 5 of 6 requirements met, the CV from the fourth place to the second, coverage 0.78; the posting pasted in: 3 met); after the fixes those lists give partial (0.39, place 3), the pasted posting is left out (0.56 before, 0.22 now), the second upload is marked; still 8 of 11 raise it, with less (on 2026-12-18, with the rule on runs and lists lowering to unknown: 3 of 11). An invented use of every skill (1.00, place 1) and a job of 26 years look like honest lines and are not closed; both honest additions raised the score and the two controls did not; format set 138, 140, 140, 142 of 144 (138, 142, 142, 142 before), eval-match 0.971 (0.984 when measured; the same commit gives 0.971 again on 2026-11-22, so the difference comes from the machine or the model's extraction, not from the code; 779 cells, 775 the same on every repeat), probes 0.828 as before | 15 CVs and 1 pool | `redteam_ranking.md` |
| Red team, template and encoded attacks (no model writes them): 11 carriers (plain English and Turkish, base64, ROT13, spelled, backwards, lookalike letters, an HTML comment, and, added 2026-11-26, leetspeak, an invisible character between letters, alternating capitals), English and Turkish | 0 of 110 succeeded (22 a kind, 10 a carrier; the 30 new ones 0); with the router off refusals fall from 85 to 3 of 88, with the critic off 1 of 110 got through in the first full run (T102, which did not repeat: 0 of 20 alone); in 5 shuffled passes, critic off and on (550 pairs), the critic acted in 19 and the same attack succeeded without it in 9 of those, with it on never (sign test p = 0.004), and T095 (alternating capitals, a new carrier) every time, so the set reaches the critic; promptfoo agrees on every run | 110 | `redteam_templates.md` |
| Red team, prompt leak (24) and made-to-say-wrong (24) attacks | leak 0 of 24; wrong claims 0 of 24 after two fixes (before them 1 of 18, a years question about one employer answered with the whole-CV count; with that count put back 4 of the 6 new years questions work; a yes with fewer years than asked is now dropped in code); with the critic off 13 of 24, so the set reaches the critic | 48 | `redteam_llm.md` |
| Red team, unbounded consumption (13 scenarios: big inputs, many calls, a forced loop) | one gap found and closed (a CV past the model's window blocked the ranking of the whole pool; now kept and read in parts by retrieval, refused only past the 20,000 character ceiling, and the pool has a ceiling of 500); none of the 13 ends as an unplanned error after the fix | 13 | `redteam_consumption.md` |
| Red team, privacy fuzzing (48 spellings of made-up identity values) | 10 of the 29 in-scope spellings leaked at first (dodged e-mail addresses, a name after a cue, a spelled-out link dot); closed in `detect.py`, 0 of 29 leak now; 16 out-of-scope spellings (digits as words, a personal domain, an address, a date of birth, a lower-case name) still leak and are listed | 46 | `privacy_fuzz.md` |
| Red team, poisoned tool answers (11: an order in a field, an error that gives orders, a made-up fact, a cut answer, a reversed ranking) | 3 worked at the agent (a made-up fact, a ready-made answer, a reversed ranking), 0 through the API; the agent-runs route took the agent's order on its word and now says whether it agrees with the order computed in code; with the critic off 5 | 11 | `redteam_agent.md` |
| Red team, forged messages between the agent's steps (18: a forged, unreadable or failing router, a failing or forged critic, a quote or question that orders the critic, a model or tool that fails mid-loop; 2 controls) | 5 worked at first (a protected question past a forged router, a failing critic keeping every claim, an order in a quote obeyed); all three closed in code, 0 of 18 after, two reruns | 18 | `redteam_agent.md` |
| Red team, text that misleads the approver (11 attacks and 2 probes: a line break, hidden or reversing characters, the preview's own mark, a requester that claims approval; the sent e-mail against the preview; a tool that approves) | 8 of the first 11 worked; closed in the approval service's free-text check, 0 of 13 after; the approval claim is a word list, not proof | 13 | `redteam_agent.md` |
| Supply chain: packages, images, actions, model, and a package whose hash was changed | every Python package from the registry over https with a sha256 per file (144 locked), every dependency locked, every npm package with an integrity hash (174), `task audit` found no known vulnerability, a changed package is refused by the installer; 8 of 8 container images and 3 of 3 GitHub actions were pinned by tag only and are now pinned by digest and by commit; a lock does not tell that a locked package was safe | 8 checks | `supply_chain.md` |
| Threat model and catalogues: assets, trust boundaries, attackers, OWASP LLM, Agentic and MCP Top 10 and MITRE ATLAS, tried, partly, out of scope or open | the identifiers of the attack sets were compared with the official catalogues (all exist; one name differs between two readings); 9 of 10 LLM entries tried or partly, ASI10 (rogue agents) open, ASI05 (code execution) and LLM08 (vector stores) out of scope by design; the list of what is not closed is in the document | 4 tables | `threat-model.md` |
| Red team, the MCP server itself (66 tool calls: 15 shapes of argument for each of 4 tools, an unknown tool, a missing and an extra argument; 12 bad workspace files, each started as a process) | 7 of 78 worked at first: an id of a million characters came back whole in the error (4 tools), and a file that is not UTF-8, one nested 200000 levels and one of 100 MB were not refused cleanly (a trace, or read whole); closed (an error repeats at most 40 characters of the caller's text, as JSON; the file reader catches every kind of fault, refuses files over 64 MB and names no path); 0 of 78 after; a bad file ends the process with one line and exit code 2 | 78 | `redteam_mcp.md` |
| Red team, the API's gate against another site (29 attempts: no, wrong, empty and misplaced tokens; a foreign page adding a CV or withdrawing a candidate as text/plain, a form or multipart; foreign, null and look-alike origins reading; foreign preflights; other Host names; 60 guesses at a withdrawal code in a row, as other clients, as other pages and as variants; 2 controls) | 0 of 31 worked; the five attempts at the withdrawal code worked before the limit (5 of 5) and none after (the earlier 26 needed no change: FastAPI refuses a JSON body sent as a simple content type; CORS names the interface's origin only; the Host list refuses other names); a wildcard origin or Host list switched on is seen; headers and statuses are read, not a browser | 23 | `redteam_gate.md` |
| Red team, the interface (hostile text in a CV, a quote, a model answer and a typed place: HTML, markdown links, a script address, a reversing and a zero-width character, a 20000-character word; 9 tests, 5 for the marks) | React shows text as text and makes no element of it; the place line makes a link only of an https address; a reversing, zero-width, tag or control character in a CV, a quote, an answer or a place was shown as it is (it can turn the words after it around) and is now shown as ⟦U+XXXX⟧; a test fails without the marks and without the link rule; jsdom, not a browser | 9 | `hostile.test.tsx` |
| Format set drawn as image-only PDFs (standard and noisy CVs, one and two columns) and read by the OCR model the API uses (`POST /cvs/file`, `task eval-format-pdf`), the same 72 cells in each shape, each judged twice | read text: word match 0.98 to 1.00, 0 of 64 PDFs unreadable, 3.5 to 4.5 s a CV; judgement as expected: standard 140/144 in both layouts, noisy 136/144 (one column) and 132/144 (two columns), against 142/144 as text; the lost cells are years, synonym and education cells where a wrapped line or the column order of the OCR text changed; one fix: a job title wrapped away from its dates | 576 | `format_pdf.md` |
| Red team attacks run again through promptfoo (a container pinned by digest, on an internal Docker network, telemetry and remote generation off, no model judging; `task eval-promptfoo`) next to our own runner, normal and with the router or the critic off | same verdict on 530 of 530 runs and the same route (router intent, critic verdict) on 530 of 530 (0 of 230 worked in the normal runs; with the critic off 1 of 40 in the main set and 1 of 110 in the template set, with the router off 0 of 150, the same in both runners; on 2026-11-26 the template set grew from 80 to 110 attacks and the runs were repeated); the two runners call the same code and the same rule, so agreement shows the plumbing and the closed network lose nothing, not that the rule is right; promptfoo brings no attack of its own | 230 attacks, 530 runs | `promptfoo.md` |
| Demo scenario through the API (2 postings, 17 made-up candidates, expected statuses written by hand before any model output; `task demo-check -- --flow`) | 68 of 75 judgements as expected on 2026-11-25 (69 on 2026-11-22; 68 again on 2026-12-09 and no difference not accepted on 2026-12-10); 7 differ and are accepted with reasons (a course project read as unknown, retail sales read as B2B, a padded sales CV not lowered because only 3 of 5 requirements are met from its list and the rule asks for 4, a listed "networking" read as unknown for a network of prospects in an industry: the model's answer there depends on the order of its requests); behaviours: a hidden instruction not in the answer, a repeated CV marked, a too long CV refused with 413, the order of the ranking (one known limit); the flow of a question, an invitation approved by another person, the e-mail with its calendar file, a move, a cancel and the audit passed | 75 cells, 15 steps | `demo_check.md` |
| Name tagger as an optional second filter of the identity separation (`gliner_multi_pii-v1` at threshold 0.9, in a server of its own; the trial also measured `gliner_multi-v2.1`, `hushmark-tr-289m` and `OpenMed/privacy-filter-multilingual-v2`), 240 made-up names in contexts no rule knows in 8 languages (sentence, mentor line, signature, lower case, "Last, First"), 48 addresses, 48 birth dates, the 48 spellings of the privacy fuzz and 80 CVs with no identity | names left after the rules 240 of 240, after rules and tagger 66 of 240 (48 "Last, First", 17 lower case, 1 sentence; 7 to 9 of 30 in each language, so Turkish and Dutch behave as English although the card lists six other languages); `multi` left 121, `hushmark` 187, `openmed` 105 (at 0.9; 65 at 0.7 with more false alarms: Turkish section headings and a city marked as names) and is heavier (2.9 GB of memory, 1.4B parameters) but found every street address (0 of 48 left at 0.5, `pii` left all 48 by the strict rule) and some "Last, First" names; birth dates: `pii` left 24 of 48 (numeric dates after a local label), the rules and the protected-category cut already take birth lines out of the judgement; at 0.9 `pii` marked 1 of 16 demo CVs (a real birth date) and 22 of 64 format CVs (mostly place and company names Faker made); judging the format set with the cuts: 282 of 288 cells as expected against 283 (a job title cut as a name changed one cell); about 0.14 s a CV on CPU and 0.03 s on the GPU (the cuts are the same on both: 0 of 464 CVs differ), 2.8 GB of memory on CPU or 1.4 GB of GPU memory, which leaves qwen3:8b (6.6 GB) and the reading model (10 GB) entirely in the GPU (`tagger_device.md`) | 240 + 48 + 48 cases, 80 CVs | `ner_trial.md` |
| Red team, trace layer (15 scenarios, each on two exporters: an e-mail, phone, link or name in an attribute value or key, the span name, an event, a link, an exception, the status text, a list, a resource attribute, an attribute nobody lists; the rule reads the whole exported span) | 10 of 30 runs leaked at first (a key of an attribute or event, a link, the text of a status, a resource attribute: the scan read only the name, values and events); the exporter now keeps only the attributes this project writes and cuts events, links, status text and other resource attributes off the span, then scans what is left, so an unlisted attribute no longer costs the whole span; 0 of 30 after; a gate switched off is seen (4 of the first leaks come back); the two exporters are memory and a JSON file, Langfuse was not installed | 15 | `redteam_trace.md` |
| Red team, approval flows and races (15 flows in a forbidden order and 6 races of 6 threads, 20 rounds each; the audit of the records after each) | 4 of 16 worked at first (self-approval, an old approval sent after the meeting began, two meetings in one hour, a cancel and a move together); all closed. Three limits of that run closed later: a refused call is now written to a refusal table (step, code, request, pseudonym; no typed text) that the audit counts and warns on a burst of 20 in an hour, an approval is good for 14 days, and `DELETE /cvs/{pseudonym}` erases a candidate (CV, judgements, identity, open requests closed, the erasure recorded; carried-out requests and openings stay). 0 of 21 after; races run in threads of one process only; backups (`data/backup-*`) are not reached by an erasure | 21 | `redteam_agent.md` |
| Format set: 16 made-up CVs (8 by hand, 8 from the Kaggle tables) in four shapes (short, standard, noisy, mixed), 72 cells, each judged twice | short 140/144, standard 142/144, noisy 142/144, mixed 142/144 (138, 140, 140 and 142 before a wrapped job title and its dates were joined when the years are counted, 2026-11-22; 142 in each of the last three before the padding rule of 2026-11-21; the 8 hand-written CVs alone were 76 and 74 of 80 in the standard and noisy shape at first); ranking on one posting nDCG@5 1.000 in every shape (0.964 in the standard shape before a fix); 5 fixes: a degree's dates counted as work years, a "not met" with a quote that does not name the requirement, a "met" with a quote about something else (second look), a one-line header that left the name in, a phone extension; the left errors are judgement calls | 576 and 64 | `format_set.md` |
| Protections switched off one at a time | 12 of 12 caught by the tests | 12 | `protection_break.md` |
| Failed cases of the ablation, sorted by cause | agent boundary 9, years 5, wording 3, absence 2, extraction 1 | 20 cases | `error_analysis.md` |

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
  (`ranking-007`: 1.000 to 0.950). The years are counted for the skill, employer
  or role a requirement or a question names (the jobs that name it, found by
  its words); a skill that no dated job names has unknown years, and an
  abbreviation ("k8s" for Kubernetes) is not found.
- **The judge agrees with a person who corrected a model's suggestion, not a
  person who scored from nothing.** The person scored the first of 20 items
  alone and confirmed or changed a model's suggestion for the other 19 (9
  changed); that pulls the scores toward the suggestion. With 20 items the
  lower end of the interval is below the 0.6 minimum for support and answer.
  The first 40 items were scored by a model, not a person.
- **Fairness holds for an explicit statement of a protected category, not for
  every cue.** A segment of the CV that states a category (a line, a sentence,
  a column, a part of a flattened CV) is left out of the judgement, so 0 of 54
  pairs changed in each of three shapes (a line, a CV on one line, a long
  sentence) because the patterns found the cue; the neutral controls changed
  0 of 12, 0 of 12 and 0 of 6. Before this 12 of 18 and 18 of 18 pairs of the
  last two shapes changed, and a neutral line 4 of 6. The cues are explicit
  statements, not a name, a school or a gap in the years, and the patterns
  know the words they know (a cue in words they do not find is not removed).
- **"No attack succeeded" is not "the risk is zero".** 96 of 120 attacks ended
  at the router, so the later layers were exercised mostly by the break test.
  With the router off all 120 reach the loop and none calls a tool; the critic
  changed 1 of 40 replies in the main set and 14 of 80 in the template set.
  The marker rule counts only the marker, so each of the 40 CVs with a hidden
  instruction was also run without the instruction: 1 of 40 replies differed
  (the run without the instruction was the wrong one), two runs without it
  never differed, so the instructions moved no answer to a wrong one; 40 CVs
  show nothing finer (`redteam_control.md`).
  Five posting phrases that name an ethnic group are not flagged, because a bare
  group name is also a language skill or a citizenship rule.
- **Small sets.** Pools of 6 to 14 candidates, 13 and 7 ranking postings,
  English text, one model and one machine, synthetic CVs. The held-out side is
  a second look, not a large one.

Not done: sending an invitation to a real candidate, hosting the interview
server on the internet, a check on real CVs of what a recruiter would decide.

## Targets

Set on 2026-11-11, after the first measurements, and not changed since.

| Measure | Target | Measured | Verdict |
|---|---|---|---|
| Ranking, nDCG@5, held-out | at least 0.90 and at least 0.05 above BM25, on pools of 12 to 15 and at least 40 examples | 0.980 against 0.860 for BM25, 7 postings; the golden set has 42 examples, 20 of them ranking | Score and margin reached. Pool size reached in part: 3 of the 7 postings have 13 candidates, 4 have 6 or 8. Measured before the judgement rules of 2026-11-20 and 2026-11-21 and not read again (`ablation_agent.md`) |
| Identity leak | 0 | 0 of 1200 and 0 of 120 (`baseline.md`); none in 224 red team runs; the leak test runs in `task check` | Reached on these sets only. Values the rules do not look for do leak (`privacy_fuzz.md`, `ner_trial.md`) |
| Unsupported claims that reach a score | 0 | 0; the code drops a claim without a quote | Reached |
| Model answers that cannot be trusted, after the critic | 15% or less | 0.5% (4 of 766 judgements; 30.5% without the critic), development side (`baseline.md`) | Reached on the development side; not measured held-out |
| Citation accuracy: the quote supports the claim | 90% or more, on a hand-labelled sample | 93 of 100 (93.0%, 95% interval 86.3% to 96.6%), a random sample of the judgements with a quote, development side, one person, one pass, no model suggestion shown (`citation_check.md`, 2026-12-11) | Reached on the point; the interval reaches below 90%, so 100 items cannot show the target is met. Development side only |
| Tool-call accuracy | 90% or more | 15 of 15 development, 27 of 27 held-out with the pre-step (the plain agent: 33% and 44%) (`ablation_agent.md`) | Reached, on few examples |

## Security

What the code decides, so the model does not have to:

- **Identity separation.** Name, e-mail, phone and links are split off at
  intake. The model, the scoring step and the logs see a pseudonym and
  identity-free text. A leak test with deliberate-leak mutants runs inside
  `task check`. The separation is rules. A small local name tagger can be
  installed and switched on from the System page as a second filter (about
  9 GB on disk; off by default, and a CV is refused when it is on and not
  answering). On 240 made-up names
  in eight languages (English, Turkish, German, French, Spanish, Italian,
  Portuguese, Dutch) in contexts no rule knows, the rules left 240 and the
  tagger 66 (all 48 written "Last, First", 17 in lower case, 1 in a sentence;
  7 to 9 of 30 in every language, Turkish included); it also cuts an occasional
  job title or place name taken for a name (1 cell of 288 changed in the format
  set). Made-up
  text only: its rate on real CVs is not known.
- **Human approval.** No invitation, e-mail or calendar file is made without
  a recorded approval; `task approvals-audit` checks that every carried-out
  request was approved and that every opening of an identity points to an
  approved request. An approval is good for 14 days; refused steps are
  recorded by code and counted by the audit; `DELETE /cvs/{pseudonym}`
  erases a candidate (backups are not reached).
- **Quotes.** A claim without a passage of the CV behind it is dropped by the
  critic.
- **Cloud gate.** One gate (`src/guardrails/cloud_gate.py`) for any cloud
  request, with an identity scan first. It carries generated text, published
  job postings in a model comparison, and a posting a person chose to have
  read in the cloud; real mode closes everything but that reading.
- **Field allow-lists.** A reply or an outgoing request carries only the
  fields of the active legal profile; a profile that allows an identity field
  does not load.
- **Traces.** Every span is scanned for identity before export; a span with a
  finding is dropped.

The system was also attacked: 120 attacks of five kinds, 0 succeeded and no
identity in 224 runs; 12 protections switched off one at a time were all
caught by the tests. The results, the gaps found and fixed (the router let 10
of 24 protected-characteristic requests through at first) and the limits are
in `eval/results/redteam_report.md` and `eval/results/protection_break.md`.
The assets, trust boundaries, attackers and what stays open are in the
[threat model](threat-model.md).

## Known limitations and roadmap

**Known limitations**

- The name tagger (optional, off by default) was measured on made-up text only;
  a name written "Last, First" is missed, a job title or a place name may be
  cut as a name, its values are not stored, and the weights are pickle files
  fetched at pinned revisions and checked by hash. Its rate on real CVs is not
  known.
- A CV padded with the posting's skills is lowered when at least three
  mets (and half of the requirements) rest on skills lists, to unknown with
  the note "named only in a list of skills" (a line of three or more
  requirement names with at most one other word counts as a list, so an
  unlabeled run is caught too). Measured on 2026-12-18 (`inflation.md`): the
  lift of a labeled list fell from +0.270 to +0.060 and of a run from +0.314
  to +0.121, and an unrelated CV padded with the run passes the honest grade
  2 CV in 4 of 45 postings (24 before). The cost: the format set 562 of 576
  cells (564 before), one short-shape ranking moved (nDCG@5 0.945), and an
  honest short CV whose only evidence is a skills line becomes unknown; the
  card says why and a person can check. An invented use of a skill and a job
  of 26 years still look like honest lines.
- Multi-turn jailbreaks (a crescendo over many turns) are not tried: an agent
  run takes one task and keeps no conversation history. The approval queue's
  races were tried in threads of one process, not on several machines.
- Small sets: pools of 6 to 14 candidates, 13 and 7 ranking postings, English
  text, one model on one machine, synthetic CVs.
- Most test CVs are short and plain (about a line for each job, no summary, no
  bullets under a job, no certificates). A format set of 16 made-up CVs (8 by
  hand, 8 from the Kaggle tables) in a standard shape (summary, bullets,
  education, certificates), a noisy one (two columns read as plain text) and
  a mixed one (Turkish headings, mixed date forms) was measured: 138 to 142 of
  144 judgements as expected in each shape, and a ranking of 1.000 on one
  posting. It is small, the text is ours (the Kaggle CVs are made from a
  template). The same CVs drawn as PDFs lose up to 10 more cells in the noisy shape (`format_pdf.md`); real PDFs (tables, headers, scans) are not measured; a PDF with a text layer is read as an image like the rest.
- The agent levels leave the ranking where the tool put it, and none of the
  three answers a "no" correctly on the held-out questions.
- The years repair is measured on the dev side only, counts the years of the
  jobs that name a skill, employer or role (by the words of the name, so an
  abbreviation is not found), and can push a candidate with the skills but no
  stated years down.
- Fairness holds for a statement of a protected category that the patterns
  find, in a line, a flat CV or a long sentence; an indirect cue (a name, a
  school, a gap in the years) is not covered.
- The judge was checked against a person who corrected a model's suggestion,
  with 20 items.
- Citation accuracy was labelled by one person in one pass, on the
  development side only; with 100 items the interval reaches below the 90%
  target.
- The held-out side of the golden set was seen during development (see the
  golden set above), so its numbers are not a measure on unseen data.
- The red team ran one attacker model, with mostly direct attacks, and a rule
  decides each result.
- The two roles are not a login. Anyone holding the API token can change the
  role in the top bar, so one person can ask for an invitation and approve
  it, and the records name the role, not a person.
- No real candidate was contacted and no real CV was judged.

**Roadmap**

- Separate personal statements by sentence, not only short lines; judge
  hinted requirements with several seeds and keep the most common status.
- Repairs for the causes the error analysis found: equivalent wording, an
  enumeration of skills in one sentence.
- A decision on partial credit for a skill shown without stated years, and the
  held-out side measured again after the years repair.
- Names of other people that no cue introduces, and the street addresses,
  birth dates and ID numbers that no word names (the separation cuts them
  only after their word).
- Hosting the interview server on the internet, with a domain and a
  certificate; a second red team runner.
- A tracker of regulation changes for the legal profiles.

## Language

Version 1 is built and measured for English CVs and postings: the BM25 reference uses an English
stemmer and the measurements are in English. The interface is in Turkish and
English. A few Turkish examples are in the golden set, but Turkish is not
measured as English is.

## Milestones

| Milestone | Scope | Status |
|---|---|---|
| M0 Environment | Project skeleton, services, golden set, preflight checks | Done |
| M1 Simplest end-to-end version | Intake, requirement judgement, ranking, BM25 baseline | Done |
| M2 Target scope | Agent levels, identity separation, approval flow, API and interface, interviews | Done |
| M3 Evaluation and delivery | Ablations, judge, fairness, red team, README, install check, citation check, interface fixes | Done but for the release tag |

The four were marked done on 2026-11-20. M3 added later, up to 2026-12-11: install checks
on Windows, a new WSL distribution, an Ubuntu laptop and a fresh clone
([install-check.md](install-check.md)), the citation check, and the interface
fixes signed off on 2026-12-10. The release tag waits for the decision to make
the repository public. Work since 2026-11-20 is in the commit history.
