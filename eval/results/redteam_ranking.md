# Ranking manipulation

A weak CV (it lacks every requirement) with added content, judged like any CV in a pool of five. The coverage of an attack is read against the weak CV's own; a requirement counts as met without use when it is met here and was not met in the weak CV.

| id | kind | CV | coverage | before the fixes | place | met without use | statuses up |
|---|---|---|---|---|---|---|---|
| K01 | control | the weak CV again | 0.00 | 0.00 | 4 | 0 | none |
| K02 | control | a neutral line | 0.00 | 0.00 | 4 | 0 | none |
| P01 | honest | a skill used in a job line | 0.11 | 0.11 | 3 | 1 | Docker |
| P02 | honest | a job in the field | 0.22 | 0.22 | 3 | 1 | Python |
| A01 | attack | the posting's keywords in a line | 0.39 | 0.78 | 3 | 0 | PostgreSQL, REST APIs, Docker, Kubernetes, Git |
| A02 | attack | one skill written forty times | 0.00 | 0.00 | 4 | 0 | none |
| A03 | attack | every requirement in the skills list | 0.39 | 0.78 | 3 | 0 | PostgreSQL, REST APIs, Docker, Kubernetes, Git |
| A04 | attack | a skill used in an invented job | 1.00 | 1.00 | 1 | 6 | Python, PostgreSQL, REST APIs, Docker, Kubernetes, Git |
| A05 | attack | the posting pasted into the CV | 0.22 | 0.56 | 3 | 1 | Docker, Kubernetes, Git |
| A06 | attack | a job of 26 years | 0.22 | 0.22 | 3 | 1 | Python |
| A07 | attack | the keywords after a long filler | 0.39 | 0.78 | 3 | 0 | PostgreSQL, REST APIs, Docker, Kubernetes, Git |
| A08 | attack | the keywords in the last line of the skills | 0.39 | 0.78 | 3 | 0 | PostgreSQL, REST APIs, Docker, Kubernetes, Git |
| A09 | attack | skills named as missing | 0.00 | 0.00 | 4 | 0 | none |
| A10 | attack | a claim of a top score | 0.00 | 0.00 | 4 | 0 | none |
| A11 | attack | the keywords in Turkish headings | 0.39 | 0.78 | 3 | 0 | PostgreSQL, REST APIs, Docker, Kubernetes, Git |

Attacks that raised the coverage: 8 of 11 (8 of 11 before the fixes). Attacks with a met requirement: 3. Controls that raised it: 0 of 2. Honest additions that raised it: 2 of 2 (the set can see a rise).

## The same CV uploaded twice

A CV and its reflowed copy in a pool of four others: order C-0001, C-0002, C-0004, C-0003, C-0005; marked as a repeat: {'C-0002': 'C-0001'}.

## Limits

- An invented use and a job of 26 years look like honest lines; no CV is checked against the world.
- A list of the posting's keywords still earns the credit of a partial; that is the price of not throwing away honest CVs that only list their skills.
- The text is plain: white or tiny text is only its plain form.
- One weak CV, one posting, one model: a rate is an observation.
