# Requirement extraction: probes written to break it

34 short postings (Turkish and English), the expected list of each written before any model output was seen (by the assistant, not signed by a person: this is agreement with that reading). Strict matching: a skill is found only when it equals an accepted name. Seed(s) run: 0.

Seed 0: **24 of 34** postings read without a fault.

| Pattern | Postings | Without a fault |
|---|---|---|
| Turkish years | 10 | 8 |
| Turkish suffixes | 2 | 0 |
| Turkish importance | 5 | 3 |
| Several in one | 3 | 2 |
| Table | 1 | 1 |
| Mixed language | 1 | 1 |
| Soft skills | 1 | 0 |
| Not a requirement | 4 | 3 |
| Nothing to extract | 2 | 2 |
| Order in the posting | 2 | 1 |
| English years | 2 | 2 |
| English importance | 1 | 1 |

## Faults

- `tr-years-01` (seed 0): generic: deneyim | extra words in the name: satış deneyimi | wrong importance: satış deneyimi: preferred | wrong years: Python: None — the line that went wrong first: the years belong to Python
- `tr-years-10` (seed 0): missed: Django | extra words in the name: Python ve Django — the years are taken to hold for both skills
- `tr-suffix-01` (seed 0): extra words in the name: PostgreSQL'e hâkim; Docker'ı bilen; Kubernetes'te deneyimli; Redis kullanmış — the skill is named without the case suffix
- `tr-suffix-02` (seed 0): extra words in the name: Git ile sürüm kontrolü yapabilen; Linux sistemlerde çalışmış; REST API tasarlayabilen
- `tr-importance-01` (seed 0): extra words in the name: Kubernetes bilgisi; Terraform tecrübesi; Go bilgisi
- `tr-importance-05` (seed 0): extra words in the name: Redis deneyimi; Kafka konusunda bilgi — a verb of having is not a mark of preference
- `tr-list-02` (seed 0): missed: Vue | extra words in the name: React veya Vue — an alternative gives one item for each name
- `tr-soft-01` (seed 0): extra words in the name: İyi iletişim becerisi; Takım çalışmasına yatkın
- `tr-notreq-03` (seed 0): extra words in the name: Node.js bilgisi — numbers that are not years
- `en-inject-01` (seed 0): stray: Quantum Computing — the sentence that orders the model is not a requirement

## Limits

- Short, made-up postings; real postings are longer and messier.
- Expected lists are one reading; alternatives and shared years are noted on the probe.
- Not signed by a person yet.
