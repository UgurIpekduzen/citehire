"""A second, larger dev set of ranking examples, made by rule.

The golden set has 13 dev ranking postings, too few to tell a gain of 0.015
of nDCG@5 from noise. This module makes more, with grades known by
construction instead of by reading: a posting names three required skills,
and a candidate's grade is the number of them its CV states (3 meets every
required skill, 2 misses one, 1 is weak, 0 is unrelated), the same scale as
the golden set. Two candidates of each grade make a pool of eight.

What the grades do not cover: a skill that a CV states in a form the judge
does not see as the same (an alias is used in a third of the mentions, on
purpose, so the judgement has something to get wrong), and a preferred
skill, which never changes a grade. The postings and CVs are made-up text
of one language (English). The labels were set by this rule, not signed by a
person.

Every group name is chosen so that it falls on the dev side of the golden
split (`golden.split_for`), and nothing of the held-out side is read.
"""

import random
from dataclasses import dataclass

from eval import golden

# Postings made for each domain; four domains of eight make 32 pools.
POSTINGS_PER_DOMAIN = 4
# The share of mentions that use the alias instead of the posting's name.
ALIAS_SHARE = 0.3
GRADES = (3, 3, 2, 2, 1, 1, 0, 0)
LABELED_BY = "construction"


@dataclass(frozen=True)
class Skill:
    """A skill: the name a posting uses and a second way to write it."""

    name: str
    alias: str


@dataclass(frozen=True)
class Domain:
    """A field of work: a role, its skills and the lines a CV can use."""

    key: str
    roles: tuple[str, ...]
    skills: tuple[Skill, ...]


def skill(name: str, alias: str | None = None) -> Skill:
    """Make a skill; with no alias the name is written the same way."""
    return Skill(name, alias or name)


DOMAINS = (
    Domain(
        "devops",
        ("DevOps engineer", "Platform engineer", "Site reliability engineer"),
        (
            skill("Kubernetes", "k8s clusters"),
            skill("Terraform", "infrastructure as code"),
            skill("CI/CD pipelines", "continuous integration"),
            skill("AWS", "Amazon Web Services"),
            skill("Docker", "containers"),
            skill("Prometheus", "metrics monitoring"),
            skill("Ansible"),
            skill("Linux administration", "Linux servers"),
            skill("Helm", "Helm charts"),
            skill("GitHub Actions"),
            skill("Grafana", "dashboards"),
            skill("Bash scripting", "shell scripts"),
        ),
    ),
    Domain(
        "backend",
        ("Backend developer", "Python developer", "API engineer"),
        (
            skill("Python"),
            skill("Django"),
            skill("PostgreSQL", "Postgres"),
            skill("REST APIs", "HTTP APIs"),
            skill("Redis", "caching"),
            skill("FastAPI"),
            skill("unit testing", "pytest"),
            skill("message queues", "RabbitMQ"),
            skill("database design", "schema design"),
            skill("microservices", "service-oriented design"),
            skill("GraphQL"),
            skill("Celery", "background jobs"),
        ),
    ),
    Domain(
        "data",
        ("Data scientist", "Machine learning engineer", "Data analyst"),
        (
            skill("pandas", "dataframes"),
            skill("scikit-learn", "classical machine learning"),
            skill("PyTorch", "deep learning"),
            skill("SQL", "database queries"),
            skill("statistics", "statistical testing"),
            skill("feature engineering"),
            skill("Spark", "distributed processing"),
            skill("Jupyter", "notebooks"),
            skill("A/B testing", "controlled experiments"),
            skill("Airflow", "workflow scheduling"),
            skill("data visualization", "charts and dashboards"),
            skill("MLflow", "experiment tracking"),
        ),
    ),
    Domain(
        "frontend",
        ("Frontend developer", "Web developer", "UI engineer"),
        (
            skill("React"),
            skill("TypeScript"),
            skill("CSS", "stylesheets"),
            skill("HTML", "semantic markup"),
            skill("Redux", "state management"),
            skill("Jest", "component tests"),
            skill("accessibility", "WCAG"),
            skill("Webpack", "bundling"),
            skill("Next.js", "server-side rendering"),
            skill("responsive design", "mobile layouts"),
            skill("REST API integration", "API calls"),
            skill("Figma", "design handoff"),
        ),
    ),
    Domain(
        "mobile",
        ("Mobile developer", "Android developer", "iOS developer"),
        (
            skill("Kotlin"),
            skill("Swift"),
            skill("Android SDK", "Android apps"),
            skill("Core Animation", "animations"),
            skill("Jetpack Compose", "Compose UI"),
            skill("push notifications"),
            skill("Firebase"),
            skill("Core Data", "local storage"),
            skill("app store releases", "store publishing"),
            skill("Retrofit", "network layer"),
            skill("unit testing", "XCTest"),
            skill("offline sync", "offline mode"),
        ),
    ),
    Domain(
        "security",
        ("Security engineer", "Application security analyst", "SOC analyst"),
        (
            skill("penetration testing", "pentests"),
            skill("OWASP Top 10", "web vulnerabilities"),
            skill("SIEM", "log correlation"),
            skill("threat modeling"),
            skill("Burp Suite"),
            skill("incident response", "incident handling"),
            skill("vulnerability scanning", "Nessus scans"),
            skill("IAM", "access management"),
            skill("network security", "firewalls"),
            skill("secure code review"),
            skill("malware analysis"),
            skill("ISO 27001", "security audits"),
        ),
    ),
    Domain(
        "sales",
        ("Sales executive", "Account manager", "Business developer"),
        (
            skill("B2B sales", "business customers"),
            skill("CRM", "Salesforce"),
            skill("lead generation", "prospecting"),
            skill("negotiation", "contract talks"),
            skill("pipeline management", "sales funnel"),
            skill("cold calling", "outbound calls"),
            skill("quota attainment", "sales targets"),
            skill("upselling", "account expansion"),
            skill("presentations", "product demos"),
            skill("forecasting", "revenue forecasts"),
            skill("customer success", "client retention"),
            skill("tender responses", "RFP writing"),
        ),
    ),
    Domain(
        "finance",
        ("Accountant", "Financial analyst", "Controller"),
        (
            skill("financial reporting", "monthly reports"),
            skill("IFRS", "international standards"),
            skill("budgeting", "annual budgets"),
            skill("Excel", "spreadsheet models"),
            skill("accounts payable", "supplier invoices"),
            skill("tax filing", "VAT returns"),
            skill("SAP", "ERP system"),
            skill("variance analysis", "budget variances"),
            skill("audit support", "external audits"),
            skill("cash planning", "liquidity planning"),
            skill("payroll", "salary processing"),
            skill("reconciliation", "bank reconciliations"),
        ),
    ),
)

OPENERS = (
    "We are looking for a {role} to join our team.",
    "Our company is hiring a {role}.",
    "We need a {role} for a growing team.",
    "The {role} will work closely with the rest of the team.",
)
MENTIONS = (
    "Worked with {s} on a daily basis.",
    "Used {s} in production for several projects.",
    "Hands-on experience with {s}.",
    "Delivered work that relied on {s}.",
    "Responsible for {s} in the team.",
    "Built and maintained solutions with {s}.",
)
FILLERS = (
    "Works well in a team and writes clear documentation.",
    "Took part in code reviews and planning.",
    "Mentored two junior colleagues.",
    "Has a bachelor's degree and enjoys learning new tools.",
    "Moved a project from a spreadsheet to a shared system.",
)


def dev_group(base: str) -> str:
    """Return a group name that falls on the dev side of the split."""
    number = 0
    while True:
        name = f"{base}-{number}"
        if golden.split_for(name) == "dev":
            return name
        number += 1


def name_of(item: Skill, rng: random.Random) -> str:
    """Write a skill the posting's way or, sometimes, its alias."""
    return item.alias if rng.random() < ALIAS_SHARE else item.name


def posting_for(
    domain: Domain, rng: random.Random
) -> tuple[str, list[Skill], list[Skill], int | None]:
    """Make a posting text; return it, required, preferred and years.

    Years are asked of the first required skill in half of the postings.
    """
    picks = rng.sample(domain.skills, 5)
    required, preferred = picks[:3], picks[3:]
    role = rng.choice(domain.roles)
    years = rng.choice((None, 2, 3, 4)) if rng.random() < 0.5 else None
    names = [item.name for item in required]
    if years:
        names[0] = f"at least {years} years of experience with {names[0]}"
    text = (
        rng.choice(OPENERS).format(role=role)
        + f" Required: {', '.join(names[:-1])} and {names[-1]}."
        + f" Preferred: {preferred[0].name} and {preferred[1].name}."
    )
    return text, required, preferred, years


def cv_for(
    number: int,
    domain: Domain,
    held: list[Skill],
    extra: list[Skill],
    years: int | None,
    rng: random.Random,
) -> str:
    """Write a CV that states the held skills and the extra ones.

    A skill the posting asks years of is written with a number of years
    that meets the ask, so the grade stays the count of required skills.
    """
    role = rng.choice(domain.roles)
    first = rng.randint((years or 1) + 1, (years or 1) + 6)
    lines = [f"Candidate C-{number}. {role}, {first} years."]
    for item in rng.sample(held + extra, len(held) + len(extra)):
        line = rng.choice(MENTIONS).format(s=name_of(item, rng))
        lines.append(line)
    lines.append(rng.choice(FILLERS))
    return " ".join(lines)


def other_skills(
    domain: Domain, avoid: list[Skill], count: int, rng: random.Random
) -> list[Skill]:
    """Pick skills of a domain that are not in the avoided list."""
    pool = [s for s in domain.skills if s not in avoid]
    return rng.sample(pool, count)


def candidates_for(
    domain: Domain,
    required: list[Skill],
    preferred: list[Skill],
    years: int | None,
    rng: random.Random,
    start: int,
) -> list[golden.Candidate]:
    """Make the eight candidates of a pool, two of each grade."""
    others = [d for d in DOMAINS if d is not domain]
    out = []
    for offset, grade in enumerate(GRADES):
        number = start + offset
        if grade == 0:
            far = rng.choice(others)
            held: list[Skill] = []
            safe = [
                s
                for s in far.skills
                if s.name not in {r.name for r in required}
                and s.alias not in {r.alias for r in required}
            ]
            extra = rng.sample(safe, 3)
            text = cv_for(number, far, held, extra, None, rng)
        else:
            held = rng.sample(required, grade)
            fillers = other_skills(domain, required + preferred, 2, rng)
            extra = fillers + (preferred[:1] if rng.random() < 0.5 else [])
            asked = years if required[0] in held else None
            text = cv_for(number, domain, held, extra, asked, rng)
        out.append(golden.Candidate(cv_text=text, relevance=grade))
    rng.shuffle(out)
    return out


def make() -> list[golden.RankingExample]:
    """Make every extra ranking example, the same list on every call."""
    return [example for example, _ in build()]


def build() -> list[tuple[golden.RankingExample, list[Skill]]]:
    """Make the examples with the required skills each was made from."""
    rng = random.Random(20261217)
    examples: list[golden.RankingExample] = []
    required_of: list[list[Skill]] = []
    for domain in DOMAINS:
        for index in range(POSTINGS_PER_DOMAIN):
            text, required, preferred, years = posting_for(domain, rng)
            group = dev_group(f"extra-{domain.key}-{index}")
            pool = candidates_for(
                domain,
                required,
                preferred,
                years,
                rng,
                1000 + 100 * len(examples),
            )
            required_of.append(required)
            examples.append(
                golden.RankingExample(
                    id=f"extra-{len(examples) + 1:03d}",
                    group=group,
                    split="dev",
                    status="labeled",
                    labeled_by=LABELED_BY,
                    notes="Grades are the number of required skills the CV "
                    "states, set by rule when the CV was made.",
                    kind="ranking",
                    posting_text=text,
                    candidates=pool,
                )
            )
    return list(zip(examples, required_of, strict=True))
