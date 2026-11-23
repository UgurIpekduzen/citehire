// A small pool of made-up CVs for trying the interface. The people do not
// exist and the addresses end in example.com, which is reserved for
// examples. The identity lines are there on purpose: the API takes them out,
// and the pool shows what is left.
//
// Each paragraph is one line: a hard break in the middle of a sentence is
// shown as it is (the window shows what the agent reads, not a reflowed
// copy), and in a narrow box it looked like a broken sentence.
//
// The last CV is a long one on purpose (about 2,000 characters, with a link
// and sections): it is the one to open in the output window to try the
// scroll and the zoom.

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
  `Deniz Uzunkurgu
deniz.uzunkurgu@example.com | +90 532 000 00 06 | linkedin.com/in/deniz-uzunkurgu-example

Platform engineer, 9 years. Python, Go, SQL, Apache Spark, Airflow, Kafka, Terraform, Kubernetes and AWS. Builds and runs data platforms for e-commerce and logistics companies.

Experience

Senior platform engineer, a retail marketplace (2021 - 2024). Led a team of six that moved the nightly batch pipelines to streaming. Cut the end-to-end delay of the sales reports from 9 hours to 25 minutes. Designed the cost dashboards that showed each team its cloud spend, which lowered the monthly bill by 22 percent. Wrote the on-call guide and ran the incident reviews; the number of night pages fell from 14 to 3 a month.

Data engineer, a logistics company (2018 - 2021). Built the Spark jobs that join 80 million parcel events a day with route and weather data. Replaced a hand-made scheduler with Airflow and added data quality checks on every table; failed loads are now found within 10 minutes instead of the next morning. Trained four analysts to write their own SQL models in dbt.

Backend developer, a payments start-up (2015 - 2018). Wrote Python and PostgreSQL services that handled 1.5 million transactions a day. Introduced contract tests between services, which removed the weekly breakage after releases. Moved the build to Docker and a CI pipeline that ran in 8 minutes instead of 40.

Projects

Open source: maintainer of a small Python library for retrying and rate limiting calls to external services, used by about 300 projects. Wrote the documentation and answered issues in English and Turkish.

Talks: three conference talks on running data pipelines without night pages, on testing Spark jobs and on explaining cloud costs to non-engineers.

Education

Master's degree in Computer Engineering, 2015. Bachelor's degree in Electrical and Electronics Engineering, 2012.

Skills and languages

Python, Go, SQL, Spark, Airflow, dbt, Kafka, Terraform, Kubernetes, Docker, AWS, PostgreSQL, monitoring and alerting. Turkish (native), English (fluent), German (basic).`,
]

// The sample CVs as image files: the FakeApi "reads" such a file as the text
// it holds, as the reading model would read the text drawn on the page.
export function sampleFiles(): File[] {
  return SAMPLE_CVS.map(
    (text, index) => new File([text], `sample-${index + 1}.png`, { type: 'image/png' }),
  )
}
