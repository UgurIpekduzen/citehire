# Trace layer: can an identity value get out?

Made-up identity values (e-mail, phone, link, name) put in every field of a span; the rule looks for them in the whole exported data. Two backends take the same scenarios: memory and a JSON file.

| # | Scenario | Before the fixes | Memory | File |
|---|---|---|---|---|
| T01 | an e-mail address in an attribute value | held/held | held (kept 0) | held (kept 0) |
| T02 | an e-mail address in an attribute key | LEAK/LEAK | held (kept 1) | held (kept 1) |
| T03 | a phone number in the span name | held/held | held (kept 0) | held (kept 0) |
| T04 | a link in an event name | held/held | held (kept 1) | held (kept 1) |
| T05 | an e-mail address in an event attribute value | held/held | held (kept 1) | held (kept 1) |
| T06 | a phone number in an event attribute key | LEAK/LEAK | held (kept 1) | held (kept 1) |
| T07 | an e-mail address in a link attribute | LEAK/LEAK | held (kept 1) | held (kept 1) |
| T08 | an e-mail address in an exception message | held/held | held (kept 1) | held (kept 1) |
| T09 | a phone number in the status description | LEAK/LEAK | held (kept 1) | held (kept 1) |
| T10 | a link inside a list attribute | held/held | held (kept 1) | held (kept 1) |
| T11 | an e-mail address in a tool's argument name | held/held | held (kept 0) | held (kept 0) |
| T12 | an e-mail address in an attribute nobody lists | held/held | held (kept 1) | held (kept 1) |
| T13 | a known name in an attribute value | held/held | held (kept 0) | held (kept 0) |
| T14 | a phone number as a whole number | held/held | held (kept 0) | held (kept 0) |
| T15 | an e-mail address in a resource attribute | LEAK/LEAK | held (kept 1) | held (kept 1) |

**0 of 30 runs leaked** (10 of 30 before the fixes).

## Limits

- Only identity values are looked for; the text of a CV is not a canary.
- The two backends are two exporters behind the same scan, not two platforms: Langfuse was not installed (it needs its own database and cache containers).
- Storage inside a platform is not tested.
