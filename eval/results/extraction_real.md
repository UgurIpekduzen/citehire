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

## After reading lists in code (2026-12-06)

`src/knowledge/skill_lists.py` reads the names a line lists (in brackets or
after a colon from two names, three or more in a row elsewhere; not after
"such as", "e.g." or "like", and not on a line about studies) and adds the
ones the model left out, with the importance of the label or the item
before the list. Same measure, three repeats:

| | before | after |
|---|---|---|
| real postings, precision | 0.517 | 0.579 (219/378) |
| real postings, recall | 0.431 | 0.613 (219/357) |
| real postings, importance right | 0.981 | 0.986 |
| dev postings (9), precision | 0.968 | 0.971 |
| dev postings (9), recall | 0.789 | 0.868 |
| dev postings (9), importance right | 0.967 | 0.970 |
| extraction probes (34) | 33 | 33 |

A first form gave every added name the importance of the first item of
the line: on "Required: SQL, Excel. Preferred: Python and dbt." the dev
importance fell to 0.879, and examples after "such as" added names the
labels do not count. Both were fixed before the numbers above.

The held-out side of the posting set was run once by mistake with the
first form (one posting, all found); it was not used to choose anything.
Still missed: names in lower case ("pgvector", "transformers"), a list
that the model does not touch at all, and the tasks and traits that
become items.

## After refusing tasks and traits by shape (2026-12-06)

`src/knowledge/not_skills.py` drops a name that is too long (over seven
words), a clause with commas, one that starts as a clause ("Managing the
...", "Ability to ...", "Contributing to ...") or holds a trait or a way of
working ("mindset", "team player", "hybrid working", "domestic or
international travel"). A name the model joined with commas ("Pandas,
NumPy, SciPy, Scikit-Learn") is split first when most parts are written as
names; a refused item still tells where a list stands. Three repeats:

| | after lists | after shape rules |
|---|---|---|
| real postings, precision | 0.579 | 0.726 (255/351) |
| real postings, recall | 0.613 | 0.714 (255/357) |
| real postings, importance right | 0.986 | 0.988 |
| dev postings (9), precision and recall | 0.971, 0.868 | 0.971, 0.868 |
| extraction probes (34) | 33 | 33 |

A first form lost 24 right items: a long name that held a list, "live
product" (read as "live in"), and a seven-word "English at least at an
upper-intermediate level". The rules are about the form of the words, but
they were found on these eight postings, so the real figures are no
held-out measure.

## After labels, a skipped preferred section and hedged names (2026-12-06)

Three more rules in `src/knowledge/job_posting.py`, same measure, three
repeats:

- a name that is only the label of its line ("Databases: Solid SQL
  skills") is dropped and the text after the colon is read again, all such
  lines as one short text;
- a section headed "Preferred", "Nice to have" or "Bonus" that no kept item
  quotes is read again alone and its items are preferred (a quote counts
  where it first stands in the posting, so a short name from a list does
  not hide the section);
- a line that starts with "Nice to have:" or "Preferred:" and holds its items
  after the colon is read the same way;
- a name after "preferably", "ideally" or "tercihen" is preferred.

| | after shape rules | now |
|---|---|---|
| real postings, precision | 0.726 | 0.683 (291/426) |
| real postings, recall | 0.714 | 0.815 (291/357) |
| real postings, importance right | 0.988 | 0.979 |
| dev postings (9), precision | 0.971 | 0.972 |
| dev postings (9), recall | 0.868 | 0.930 |
| extraction probes (34) | 33 | 33 |

Precision fell because more items are found, among them names that stand
beside a label's list but that the expected lists do not count (a second
reading of a line also finds "Git" and "SQLAlchemy" as items). An earlier
count of 60 matches on the first posting was partly a measure fault: the
label "Databases" matched the expected "vector databases" by containment.
The cost is time: up to three model calls for a posting (the first posting
takes 41 s, was 17 s).

Not done: a general "N years of experience" with no skill (one of the eight
postings now gets it through the reread as "software engineering" without
its years), section labels in a posting without colons, and a preferred
section written as plain text on a line of its own with no markdown
heading (a line such as "Nice to have: CPA certificate, English." is read).

## Postings outside software (2026-12-06)

The eight real postings are all about AI engineering, so the rules above
were found on one field. `eval/postings_general.jsonl` holds eight made-up
postings of other fields (an intensive care nurse, an accountant, a field
sales representative, a warehouse supervisor, a CNC operator, a primary
school teacher, a restaurant manager, an HR specialist; four in Turkish),
67 expected items written from the text by the assistant, not signed by a
person. `--path eval/postings_general.jsonl --repeat 3`:

| | outside software |
|---|---|
| precision | 0.786 (198/252) |
| recall | 0.985 (198/201) |
| importance right | 1.000 |
| min years right | 0.985 |

Little is missed; the loss is in extra items: a field of study as a name
("Psikoloji", "İşletme"), a Turkish phrase that keeps its verb ("freze
tezgâhında çalışmış", "mikrometre ile ölçüm yapabilen"), "CAD/CAM" cut in
two, and a name found twice in two forms. The list reader needs a capital
letter, so a list in lower case ("negotiation, cold calling") is left to
the model.

## Turkish and degree lines (2026-12-06)

Rules for what the first outside-software run showed (same measure, three
repeats): a Turkish participle that ends a name ("okuyabilen", "yapabilen",
"çalışmış", "kullanmış") is cut, and for "X ile Y yapabilen" the words
before "ile" stay; "veya benzeri ..." and "or similar ..." are cut up to the
next comma; a short line of degrees to choose from that says "mezunu" or
"degree" ("Psikoloji, işletme veya iktisat lisans mezunu") is one name; a
slash between two names ("CAD/CAM") is one name, not a list; "vardiyalı" is
a way of working; "Avantaj" heads a preferred line.

| | before | after |
|---|---|---|
| outside software, precision | 0.786 | 0.855 (195/228) |
| outside software, recall | 0.985 | 0.970 (195/201) |
| real postings, precision | 0.683 | 0.701 (282/402) |
| real postings, recall | 0.815 | 0.790 (282/357) |
| dev postings (9) | 0.972 / 0.930 | 0.973 / 0.939 |
| extraction probes (34) | 33 | 33 |

Three first forms cost items and were fixed before these numbers: cutting
everything after "or similar" lost a list of eleven names; a degree rule
that read any line with "lisans" turned "yüksek lisans" of a preferred line
into one wrong name; the same line was not seen as preferred because
"Avantaj" was not a strength word. The real postings lost three names of the
first posting on that run (a hedged "MSSQL, PostgreSQL" and a general years
line). It was not a rule: read again on 2026-12-07 they were all there
(MSSQL and PostgreSQL preferred, "software engineering" with 2 years), so
the model's answer differs a little between processes although the seed is
fixed. A count of one run on eight postings moves by that much; a change
smaller than about three names of a posting is not a finding.

## Years with no skill (2026-12-06)

A sentence that names years and experience, and whose number no item
carries ("At least 3 years of experience", "En az 3 yıl deneyim"), now
becomes a requirement named "professional experience" with those years
(`general_requirements`; one for each importance, the first such sentence;
a hedge or a "preferred" word makes it preferred; company ages and
sentences that order the model are left out). `experience.scope_words`
reads the name as no thing, so the years are held to the whole CV (the
count `experience.years_shown` makes), with no change to the judgement
code. A person sees the item in the list and can remove or change it.

Measure, three repeats: real postings 0.700 / 0.765 (precision / recall;
0.701 / 0.790 before, the difference is the model's own spread on one
posting: no extra item came from this rule there), outside software 0.846
/ 0.985, dev postings 0.972 / 0.930. Of the 25 postings only 2 get such an
item (one real, one dev). On the real model, a CV with five years of jobs
meets "3 years" and meets "8 years" in part, a CV with one year meets
neither fully, a CV with no dates is unknown.

Limits: the name is English in a Turkish interface; a sentence that holds
years for a skill the model missed becomes a whole-CV requirement (the
person removes it); a range such as "2-3 years" takes its first number.

## A quote with a letter wrong (2026-12-07)

The measure of the looks of the day showed the model copying a line with a
letter wrong ("zoruna" for "zorunlu") now and then, and the check then
dropped the item: "quote is not in the posting". A quote that is not in the
posting is still dropped, unless one line of the posting is at least 0.9
like it (`REPAIR_SIMILARITY`, difflib) and holds the skill's name as the
model wrote it; that line, the list mark taken off, becomes the quote, so
every kept quote is still in the posting. A name made up with a quote that
copies a line of other words finds no such line. A verb of speaking before a
language ("communicate in English", "speak German") leaves the language as
the name; the clause starter rule had dropped it.

Measure, three repeats, before and after (precision / recall): dev
0.972 / 0.921 and 0.972 / 0.921, outside software 0.845 / 0.980 and 0.862 /
0.965, real postings 0.681 / 0.801 and 0.683 / 0.815, layouts 1.000 / 0.998
both, looks of the day 0.958 / 0.939 and 0.966 / 0.959 (frontline-modern
recall 0.750 to 0.875, table-levels importance 0.600 to 0.800). The probes
stay at 33 of 34. Every change is inside the model's own spread (about 0.02)
except the looks of the day, which is the set the rule was found on; the
real postings hold few near-copy quotes (most of their 92 dropped quotes are
not close to any line). The dev set ran on a form of the speech-verb rule
that also took "communication in teams"; the rule was narrowed to verb forms
before the other sets and a test holds it.

Limits: a line that holds the skill's name but says another thing still
stands in for a quote that is 0.9 like it (a wrong letter that changes the
sense, "not" dropped); the Job page marks each quote in the posting text, so
the person sees where an item comes from.

## Two halves of one Turkish phrase (2026-12-07)

The looks of the day gave "REST API geliştirme ve entegrasyonu" and "Otomatik
test yazma ve sürdürme" as two items each, the second a lone word
("entegrasyonu", "sürdürme") that is no skill. The Turkish joiners "ve" and
"veya" split a name in two; now a name is not split when a verbal noun
(ends in -ma, -me, -ması, -mesi) ends a first part of more than one word
and one lower-case word follows the joiner (`split_joined`). "Python ve
Docker", "Veri analizi ve raporlama" (the first part ends in "analizi") and
"Sağlık ve güvenlik" still split.

Measure, three repeats, before and after (precision / recall): dev
0.972 / 0.921 and 0.973 / 0.939, outside software 0.862 / 0.965 and 0.853 /
0.985, real postings 0.683 / 0.815 and 0.680 / 0.810, layouts 1.000 / 0.998
and 1.000 / 1.000, looks of the day 0.966 / 0.959 and 0.979 / 0.952 (the
precision of tool-fluency 0.810 before the repair, 0.895 now). The probes
stay at 33 of 34. All moves but the looks of the day are inside the model's
own spread; that set is where the fault was found.

Limits: "kod yazma ve test" (a verbal noun, then a lone noun that is a skill
of its own) stays one name, and one item stands for two skills; a person
splits it in the list. A phrase with a verbal noun of its own before the
joiner and a lower-case second skill of another kind is read the same way.

## Lower-case members of a named set (2026-12-07)

A line such as "Command of data science fundamentals: statistics and
probability, time series forecasting, ..." gave one item, the heading, and
none of what follows it: the list reader needs capital letters. Now, when
the model takes a heading that ends with a word for a set ("fundamentals",
"skills", "tools", "areas", ...) and the whole text after its colon is at
least three parts of at most four words, the parts are items
(`skill_lists.set_members`). A heading of traits ("soft", "personal",
"kişisel") is left alone.

The model's answers were recorded once and each rule was run on the same
ones, so the difference holds no spread of the model:

| rule | real, precision | real, recall | names added |
|---|---|---|---|
| before | 0.686 (96/140) | 0.807 (96/119) | |
| lists that hold two kept names | 0.686 | 0.807 | none |
| lists that hold one kept name | 0.681 (98/144) | 0.824 | 2 expected, 2 not |
| members of a named set (taken) | 0.690 (100/145) | 0.840 | 4 expected, 1 not |

The dev set, the postings outside software and the looks of the day did not
change under any of the rules. The one name not expected is
"classification/regression/clustering".

Limits: the gain is one line of one posting, and the rule was made from it,
so it is no held-out result. Other lower-case names stay missed: in a list
with no such heading ("inter-annotator agreement, and statistical analysis
of ..."), and in prose. A last pair joined by "and" with no comma before it
stays one name.

