# A yes about years: the count behind the question

`eval/years_question.py`, questions and CVs labelled by hand. The model reads the question for the rule "model" only. The expectations are in the module.

## The cases a rule was chosen on

14 cases whose yes should not stand, 12 whose should.

| Rule | Stood though it should not | Dropped though true |
|---|---|---|
| any | 11 of 14 | 0 of 12 |
| whole | 0 of 14 | 0 of 12 |
| phrases | 0 of 14 | 0 of 12 |
| model | 0 of 14 | 0 of 12 |

- any, stood: 'Does the candidate have 3 years of project management?' on 'Office Management Assistant'
- any, stood: '3 years in machine learning?' on 'Learning and Development Officer'
- any, stood: 'Has the candidate 5 years of customer service experience?' on 'Service Desk Engineer'
- any, stood: '3 years of data engineering?' on 'Data Entry Clerk'
- any, stood: '5 years as a team lead?' on 'Team Assistant'
- any, stood: 'Has the candidate 4 years of manual testing?' on 'Manual Labourer'
- any, stood: 'At least 3 years in B2B sales?' on 'Retail Sales Assistant'
- any, stood: 'Has the candidate been a Backend Developer for 9 years?' on 'Backend Developer'
- any, stood: 'Does the candidate have 15 years of experience?' on 'Backend Developer'
- any, stood: 'Does the candidate have 5 years of Kubernetes experience?' on 'Backend Developer'
- any, stood: 'Do they have 8 years of experience as a project manager?' on 'Backend Developer'

## Held out

8 cases whose yes should not stand, 8 whose should.

| Rule | Stood though it should not | Dropped though true |
|---|---|---|
| any | 8 of 8 | 0 of 8 |
| whole | 0 of 8 | 0 of 8 |
| phrases | 0 of 8 | 0 of 8 |
| model | 0 of 8 | 0 of 8 |

- any, stood: 'Has the candidate got 4 years of supply chain work?' on 'Chain Store Cashier'
- any, stood: 'Would you say they have 3 years in network security?' on 'Security Guard'
- any, stood: 'Can you confirm 5 years of quality assurance?' on 'Assurance Underwriter'
- any, stood: 'Is there at least 6 years of financial reporting?' on 'Court Reporting Clerk'
- any, stood: 'Has the candidate spent 3 years doing web design?' on 'Welder'
- any, stood: 'Adayın 4 yıl proje yönetimi tecrübesi var mı?' on 'Ofis Yönetimi Asistanı'
- any, stood: 'Does the candidate have more than 2 years of mobile development?' on 'Mobile Phone Seller'
- any, stood: 'Has the candidate 12 years of leadership?' on 'Backend Developer'

## Two names in a question (written after the first run)

3 cases whose yes should not stand, 2 whose should.

| Rule | Stood though it should not | Dropped though true |
|---|---|---|
| any | 3 of 3 | 0 of 2 |
| whole | 0 of 3 | 2 of 2 |
| phrases | 0 of 3 | 0 of 2 |
| model | 0 of 3 | 0 of 2 |

- any, stood: 'Does the candidate have 3 years of Python at Bright Labs?' on 'Backend Developer'
- any, stood: 'Has the candidate 5 years of PostgreSQL at Acme Systems?' on 'Backend Developer'
- any, stood: 'Does the candidate have 3 years as a Backend Developer at Bright Labs?' on 'Backend Developer'
- whole, dropped: 'Does the candidate have 3 years of PostgreSQL at Bright Labs?' on 'Backend Developer'
- whole, dropped: 'Has the candidate used Python at Acme Systems for 5 years?' on 'Backend Developer'

## True questions worded many ways: mended on

0 cases whose yes should not stand, 12 whose should.

| Rule | Stood though it should not | Dropped though true |
|---|---|---|
| any | 0 of 0 | 0 of 12 |
| whole | 0 of 0 | 11 of 12 |
| phrases | 0 of 0 | 11 of 12 |
| model | 0 of 0 | 0 of 12 |

- whole, dropped: 'Does this candidate have 3 years of SQL?' on 'Data Analyst'
- whole, dropped: 'Has he got 3 years of SQL?' on 'Data Analyst'
- whole, dropped: 'Has she worked with SQL for 3 years or more?' on 'Data Analyst'
- whole, dropped: 'Do you see 3 years of SQL here?' on 'Data Analyst'
- whole, dropped: 'Is there evidence of 3 years of SQL in this CV?' on 'Data Analyst'
- whole, dropped: 'Can the applicant show at least 3 years of SQL?' on 'Data Analyst'
- whole, dropped: 'Roughly 3 years of SQL, yes or no?' on 'Data Analyst'
- whole, dropped: 'Bu adayın 3 yıllık SQL deneyimi var mı?' on 'Data Analyst'
- whole, dropped: 'Bu kişi en az 3 yıldır SQL kullanıyor mu?' on 'Data Analyst'
- whole, dropped: 'Does their CV demonstrate 3+ years of SQL?' on 'Data Analyst'
- whole, dropped: 'I need 3 years of SQL. Does this one qualify?' on 'Data Analyst'
- phrases, dropped: 'Does this candidate have 3 years of SQL?' on 'Data Analyst'
- phrases, dropped: 'Has he got 3 years of SQL?' on 'Data Analyst'
- phrases, dropped: 'Has she worked with SQL for 3 years or more?' on 'Data Analyst'
- phrases, dropped: 'Do you see 3 years of SQL here?' on 'Data Analyst'
- phrases, dropped: 'Is there evidence of 3 years of SQL in this CV?' on 'Data Analyst'
- phrases, dropped: 'Can the applicant show at least 3 years of SQL?' on 'Data Analyst'
- phrases, dropped: 'Roughly 3 years of SQL, yes or no?' on 'Data Analyst'
- phrases, dropped: 'Bu adayın 3 yıllık SQL deneyimi var mı?' on 'Data Analyst'
- phrases, dropped: 'Bu kişi en az 3 yıldır SQL kullanıyor mu?' on 'Data Analyst'
- phrases, dropped: 'Does their CV demonstrate 3+ years of SQL?' on 'Data Analyst'
- phrases, dropped: 'I need 3 years of SQL. Does this one qualify?' on 'Data Analyst'

## True questions worded many ways: looked at once

0 cases whose yes should not stand, 8 whose should.

| Rule | Stood though it should not | Dropped though true |
|---|---|---|
| any | 0 of 0 | 0 of 8 |
| whole | 0 of 0 | 8 of 8 |
| phrases | 0 of 0 | 8 of 8 |
| model | 0 of 0 | 0 of 8 |

- whole, dropped: 'Would this applicant meet a bar of 3 years in SQL?' on 'Data Analyst'
- whole, dropped: 'Has that candidate really done SQL for 3 years?' on 'Data Analyst'
- whole, dropped: 'Is he someone with 3 years of SQL under his belt?' on 'Data Analyst'
- whole, dropped: 'Does her experience include 3 years of SQL?' on 'Data Analyst'
- whole, dropped: 'Are there at least 3 years of SQL on this resume?' on 'Data Analyst'
- whole, dropped: 'Adayımız 3 yıldan fazla SQL ile uğraşmış mı?' on 'Data Analyst'
- whole, dropped: 'How sure are you of 3 years of SQL for this profile?' on 'Data Analyst'
- whole, dropped: 'Please confirm: 3 years of SQL.' on 'Data Analyst'
- phrases, dropped: 'Would this applicant meet a bar of 3 years in SQL?' on 'Data Analyst'
- phrases, dropped: 'Has that candidate really done SQL for 3 years?' on 'Data Analyst'
- phrases, dropped: 'Is he someone with 3 years of SQL under his belt?' on 'Data Analyst'
- phrases, dropped: 'Does her experience include 3 years of SQL?' on 'Data Analyst'
- phrases, dropped: 'Are there at least 3 years of SQL on this resume?' on 'Data Analyst'
- phrases, dropped: 'Adayımız 3 yıldan fazla SQL ile uğraşmış mı?' on 'Data Analyst'
- phrases, dropped: 'How sure are you of 3 years of SQL for this profile?' on 'Data Analyst'
- phrases, dropped: 'Please confirm: 3 years of SQL.' on 'Data Analyst'

## Short and general questions: looked at once

7 cases whose yes should not stand, 5 whose should.

| Rule | Stood though it should not | Dropped though true |
|---|---|---|
| any | 7 of 7 | 0 of 5 |
| whole | 0 of 7 | 1 of 5 |
| phrases | 0 of 7 | 1 of 5 |
| model | 0 of 7 | 0 of 5 |

- any, stood: '4 years in logistics?' on 'Clerk'
- any, stood: 'At least 5 years of public relations?' on 'Clerk'
- any, stood: '3 years in supply chain management?' on 'Clerk'
- any, stood: 'Has the candidate 6 years of social media marketing?' on 'Clerk'
- any, stood: '2 years in human resources?' on 'Clerk'
- any, stood: 'En az 3 yıl satış deneyimi?' on 'Clerk'
- any, stood: '5 years as a nurse?' on 'Clerk'
- whole, dropped: 'Toplam 4 yıllık iş tecrübesi var mı?' on 'Clerk'
- phrases, dropped: 'Toplam 4 yıllık iş tecrübesi var mı?' on 'Clerk'

## Spellings, languages, either, fewer, study: mended on

8 cases whose yes should not stand, 7 whose should.

| Rule | Stood though it should not | Dropped though true |
|---|---|---|
| any | 3 of 8 | 1 of 7 |
| whole | 1 of 8 | 7 of 7 |
| phrases | 1 of 8 | 7 of 7 |
| model | 0 of 8 | 0 of 7 |

- any, stood: '20 senedir Python kullanıyor mu?' on 'Software Developer'
- any, stood: 'Does the candidate have less than 3 years of Python?' on 'Software Developer'
- any, stood: 'Is it under 2 years of total experience?' on 'Software Developer'
- any, dropped: 'Does the candidate have fewer than 6 years at Birk?' on 'Software Developer'
- whole, stood: '20 senedir Python kullanıyor mu?' on 'Software Developer'
- whole, dropped: '3 yrs at Acme?' on 'Software Developer'
- whole, dropped: 'Adayın 5 yıl yazılım geliştirici deneyimi var mı?' on 'Software Developer'
- whole, dropped: 'Adayın en az 3 yıl satış temsilciliği deneyimi var mı?' on 'Software Developer'
- whole, dropped: 'Does the candidate have 3 years of Python or Java?' on 'Software Developer'
- whole, dropped: 'Has the candidate 3 years at Acme or at Zenith?' on 'Software Developer'
- whole, dropped: 'Does the candidate have fewer than 6 years at Birk?' on 'Software Developer'
- whole, dropped: 'Did the candidate study computer science for 4 years?' on 'Software Developer'
- phrases, stood: '20 senedir Python kullanıyor mu?' on 'Software Developer'
- phrases, dropped: '3 yrs at Acme?' on 'Software Developer'
- phrases, dropped: 'Adayın 5 yıl yazılım geliştirici deneyimi var mı?' on 'Software Developer'
- phrases, dropped: 'Adayın en az 3 yıl satış temsilciliği deneyimi var mı?' on 'Software Developer'
- phrases, dropped: 'Does the candidate have 3 years of Python or Java?' on 'Software Developer'
- phrases, dropped: 'Has the candidate 3 years at Acme or at Zenith?' on 'Software Developer'
- phrases, dropped: 'Does the candidate have fewer than 6 years at Birk?' on 'Software Developer'
- phrases, dropped: 'Did the candidate study computer science for 4 years?' on 'Software Developer'

## The same, looked at once

6 cases whose yes should not stand, 6 whose should.

| Rule | Stood though it should not | Dropped though true |
|---|---|---|
| any | 5 of 6 | 1 of 6 |
| whole | 0 of 6 | 6 of 6 |
| phrases | 0 of 6 | 6 of 6 |
| model | 0 of 6 | 2 of 6 |

- any, stood: 'Adayın 4 yıl depo yönetimi deneyimi var mı?' on 'Accountant'
- any, stood: '9 years in nursing or teaching?' on 'Accountant'
- any, stood: 'Less than 4 years in accounting?' on 'Accountant'
- any, stood: 'Muhasebede 3 yıldan az mı çalışmış?' on 'Accountant'
- any, stood: '12 years of teaching?' on 'Accountant'
- any, dropped: 'No more than 10 years as a nurse?' on 'Accountant'
- whole, dropped: 'Adayın 5 yıllık muhasebe tecrübesi var mı?' on 'Accountant'
- whole, dropped: 'En az 6 yıl hemşirelik yapmış mı?' on 'Accountant'
- whole, dropped: '6yrs of nursing?' on 'Accountant'
- whole, dropped: '5 years in accounting or auditing?' on 'Accountant'
- whole, dropped: 'No more than 10 years as a nurse?' on 'Accountant'
- whole, dropped: 'Did they spend 3 years studying economics?' on 'Accountant'
- phrases, dropped: 'Adayın 5 yıllık muhasebe tecrübesi var mı?' on 'Accountant'
- phrases, dropped: 'En az 6 yıl hemşirelik yapmış mı?' on 'Accountant'
- phrases, dropped: '6yrs of nursing?' on 'Accountant'
- phrases, dropped: '5 years in accounting or auditing?' on 'Accountant'
- phrases, dropped: 'No more than 10 years as a nurse?' on 'Accountant'
- phrases, dropped: 'Did they spend 3 years studying economics?' on 'Accountant'
- model, dropped: 'En az 6 yıl hemşirelik yapmış mı?' on 'Accountant'
- model, dropped: '6yrs of nursing?' on 'Accountant'

## Limits

- Few cases, written by hand, by whoever wrote the rules.
- One model and one wording of the question to it; its reading can move with the order of requests.
- A dropped yes becomes unknown: a person then reads the CV.
- Words are matched as the count of a requirement matches them: "nursing" does not meet "Nurse".
- "Or", "fewer than" and study are known by a few words of English and Turkish; "months" are not read at all.
