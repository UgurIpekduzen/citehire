# Years of a many-word thing: which jobs count

`eval/years_scope.py`, jobs and things labelled by hand. No model.

## The cases the rule was chosen on

14 cases that should not count, 23 that should.

| Rule | Counted though it should not | Not counted though it should |
|---|---|---|
| any | 14 of 14 | 2 of 23 |
| all | 3 of 14 | 6 of 23 |
| line | 0 of 14 | 7 of 23 |
| near | 0 of 14 | 9 of 23 |
| application | 0 of 14 | 4 of 23 |

Cases a rule got wrong:

- any, counted: 'project management' for 'Office Management Assistant'
- any, counted: 'machine learning' for 'Learning and Development Officer'
- any, counted: 'data engineering' for 'Data Entry Clerk'
- any, counted: 'release process' for 'Process Engineer'
- any, counted: 'customer service' for 'Service Desk Engineer'
- any, counted: 'project management' for 'Project Accountant'
- any, counted: 'B2B sales' for 'Retail Sales Assistant'
- any, counted: 'manual testing' for 'Manual Labourer'
- any, counted: 'team lead' for 'Team Assistant'
- any, counted: 'support queue' for 'Software Support Technician'
- any, counted: 'machine learning' for 'Machine Operator'
- any, counted: 'customer service' for 'Sales Executive'
- any, counted: 'data engineering' for 'Mechanical Engineer'
- any, counted: 'project management' for 'Developer'
- any, not counted: 'B2B sales' for 'Account Executive'
- any, not counted: 'manual testing' for 'QA Analyst'
- all, counted: 'customer service' for 'Sales Executive'
- all, counted: 'data engineering' for 'Mechanical Engineer'
- all, counted: 'project management' for 'Developer'
- all, not counted: 'manual testing' for 'Manual Test Engineer'
- all, not counted: 'team lead' for 'Team Leader'
- all, not counted: 'applied machine learning' for 'Machine Learning Engineer'
- all, not counted: 'leading shift teams' for 'Shift Team Leader'
- all, not counted: 'B2B sales' for 'Account Executive'
- all, not counted: 'manual testing' for 'QA Analyst'
- line, not counted: 'manual testing' for 'Manual Test Engineer'
- line, not counted: 'team lead' for 'Team Leader'
- line, not counted: 'applied machine learning' for 'Machine Learning Engineer'
- line, not counted: 'leading shift teams' for 'Shift Team Leader'
- line, not counted: 'Python development' for 'Developer'
- line, not counted: 'B2B sales' for 'Account Executive'
- line, not counted: 'manual testing' for 'QA Analyst'
- near, not counted: 'manual testing' for 'Manual Test Engineer'
- near, not counted: 'team lead' for 'Team Leader'
- near, not counted: 'applied machine learning' for 'Machine Learning Engineer'
- near, not counted: 'leading shift teams' for 'Shift Team Leader'
- near, not counted: 'Python development' for 'Developer'
- near, not counted: 'B2B sales' for 'Account Executive'
- near, not counted: 'project management' for 'Team Lead'
- near, not counted: 'data engineering' for 'Developer'
- near, not counted: 'manual testing' for 'QA Analyst'
- application, not counted: 'applied machine learning' for 'Machine Learning Engineer'
- application, not counted: 'Python development' for 'Developer'
- application, not counted: 'B2B sales' for 'Account Executive'
- application, not counted: 'manual testing' for 'QA Analyst'

## Held out: written before the application was changed

14 cases that should not count, 16 that should.

| Rule | Counted though it should not | Not counted though it should |
|---|---|---|
| any | 14 of 14 | 0 of 16 |
| all | 3 of 14 | 0 of 16 |
| line | 0 of 14 | 0 of 16 |
| near | 0 of 14 | 0 of 16 |
| application | 0 of 14 | 0 of 16 |

Cases a rule got wrong:

- any, counted: 'supply chain' for 'Chain Store Cashier'
- any, counted: 'supply chain' for 'Supply Teacher'
- any, counted: 'business intelligence' for 'Business Development Manager'
- any, counted: 'network security' for 'Security Guard'
- any, counted: 'network security' for 'Network Sales Agent'
- any, counted: 'product design' for 'Product Demonstrator'
- any, counted: 'quality assurance' for 'Assurance Underwriter'
- any, counted: 'financial reporting' for 'Court Reporting Clerk'
- any, counted: 'public relations' for 'Public Works Labourer'
- any, counted: 'warehouse management' for 'Account Manager'
- any, counted: 'mobile development' for 'Mobile Phone Seller'
- any, counted: 'web design' for 'Welder'
- any, counted: 'supply chain' for 'Cook'
- any, counted: 'risk analysis' for 'Lab Technician'
- all, counted: 'web design' for 'Welder'
- all, counted: 'supply chain' for 'Cook'
- all, counted: 'risk analysis' for 'Lab Technician'

## Limits

- Cases written by hand, few; a rule of words reads no meaning.
