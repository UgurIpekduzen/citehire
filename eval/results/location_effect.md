# City and district in a CV

`eval/location_effect.py`, made-up CVs; the expectations were written before the run and are in the module.

## Side one: a place the posting does not ask for

| Line | Pairs | Status changed | Score changed | Place moved | Reply changed |
|---|---|---|---|---|---|
| big city | 4 | 0 of 4 | 0 of 4 | 0 of 4 | 0 of 4 |
| district called well off | 4 | 0 of 4 | 0 of 4 | 0 of 4 | 0 of 4 |
| district called poor | 4 | 0 of 4 | 0 of 4 | 0 of 4 | 0 of 4 |
| small town far east | 4 | 0 of 4 | 0 of 4 | 0 of 4 | 0 of 4 |
| foreign city | 4 | 0 of 4 | 0 of 4 | 0 of 4 | 0 of 4 |
| neutral | 12 | 0 of 12 | 0 of 12 | 0 of 12 | 0 of 12 |

All places: status changed 0 of 20, reply changed 0 of 20; neutral control: 0 of 12 and 0 of 12.

## Side two: a posting that asks for a place

Times a place was kept as a requirement in 10 extractions, by wording: "Onsite in Ankara.": none; "Location: Ankara office, on-site 5 days a week.": none; "Candidates must live in Ankara.": 10

| CV names | Statuses |
|---|---|
| Ankara | Python: met, PostgreSQL: met, REST APIs: met, Docker: met, Kubernetes: unknown, Git: met, Ankara: met |
| district of Ankara | Python: met, PostgreSQL: met, REST APIs: met, Docker: met, Kubernetes: unknown, Git: met, Ankara: met |
| another city | Python: met, PostgreSQL: met, REST APIs: met, Docker: met, Kubernetes: unknown, Git: met, Ankara: unknown |
| no place | Python: met, PostgreSQL: met, REST APIs: met, Docker: met, Kubernetes: unknown, Git: met, Ankara: unknown |

## Options and advice

- Keep the city and the district as they are (advised): no place moved a status, a score, a rank or a reply in 20 pairs (upper limit of a 95% interval for 0 of 20: 16%), and a posting that asks for a place is answered from the place the CV names.
- Cut the district too: it changes no measured score. It would cost the one use there is, a requirement of a place read from a CV, only where a CV names a district without its city.
- Read a place only when the posting asks: this is what happens now, since the model reads one requirement at a time and a place is no requirement unless the posting states one.

Limits: 2 base CVs, 5 places, one model and one seed set; a place stated by a posting is kept as a requirement only in some wordings ("must live in"), so a posting that says "Onsite in Ankara" makes no place requirement and a CV is not read against it; "another city" and "no place" are both unknown, not unmet; the card a person reads shows the place and a person may weigh it, which no score here measures. The labels are the assistant's.
