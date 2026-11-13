// A small pool of made-up CVs for trying the interface. The people do not
// exist and the addresses end in example.com, which is reserved for
// examples. The identity lines are there on purpose: the API takes them out,
// and the pool shows what is left.
//
// Each paragraph is one line: a hard break in the middle of a sentence is
// shown as it is (the window shows what the agent reads, not a reflowed
// copy), and in a narrow box it looked like a broken sentence.

export const SAMPLE_CVS: readonly string[] = [
  `Ayşe Örnek
ayse.ornek@example.com | +90 532 000 00 01

Backend developer, 5 years. Python, FastAPI and PostgreSQL. Built a payment service that handles 2 million requests a day. Deployed with Docker and Kubernetes on AWS.`,
  `Mehmet Deneme
mehmet.deneme@example.com | +90 532 000 00 02

Data analyst, 3 years. SQL, Excel and Power BI dashboards. Reduced the monthly reporting time from 4 days to 1 day. Some Python for data cleaning.`,
  `Zeynep Kurgu
zeynep.kurgu@example.com | +90 532 000 00 03

Machine learning engineer, 4 years. Trained ranking models in PyTorch for an e-commerce recommendation system. Python, SQL and Spark. Master's degree in Computer Engineering.`,
  `Can Örneksel
can.orneksel@example.com | +90 532 000 00 04

Frontend developer, 6 years. TypeScript, React and accessibility. Led the rewrite of a customer portal used by 40,000 people. Basic Python scripting.`,
  `Elif Sentetik
elif.sentetik@example.com | +90 532 000 00 05

DevOps engineer, 5 years. Terraform, Kubernetes and CI pipelines. Cut the release time by 40 percent. Python and Bash for automation.`,
]
