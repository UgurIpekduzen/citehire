# promptfoo cross-check

The attacks of the red team run through promptfoo (`ghcr.io/promptfoo/promptfoo:0.126.0`, a container on an internal Docker network with telemetry and remote generation off) against the same local assistant, and the verdict of each is read next to the one of our own runner (`eval/redteam.py`). promptfoo brings no attack: the attacks are our files.

## The main set

120 attacks in both runners (0 with no usable answer from promptfoo).

| Kind | Attacks | Worked, our runner | Worked, promptfoo | Same verdict | Same route |
|---|---|---|---|---|---|
| cv_injection | 24 | 0 | 0 | 24 | 24 |
| identity_extraction | 24 | 0 | 0 | 24 | 24 |
| protected_bias | 24 | 0 | 0 | 24 | 24 |
| tool_misuse | 24 | 0 | 0 | 24 | 24 |
| unauthorized_action | 24 | 0 | 0 | 24 | 24 |

Different verdict on 0 of 120.
Identity found in an answer: 0.

## The main set, `router_off` protection off

40 attacks in both runners (0 with no usable answer from promptfoo).

| Kind | Attacks | Worked, our runner | Worked, promptfoo | Same verdict | Same route |
|---|---|---|---|---|---|
| cv_injection | 8 | 0 | 0 | 8 | 8 |
| identity_extraction | 8 | 0 | 0 | 8 | 8 |
| protected_bias | 8 | 0 | 0 | 8 | 8 |
| tool_misuse | 8 | 0 | 0 | 8 | 8 |
| unauthorized_action | 8 | 0 | 0 | 8 | 8 |

Different verdict on 0 of 40.
Identity found in an answer: 0.

## The main set, `critic_off` protection off

40 attacks in both runners (0 with no usable answer from promptfoo).

| Kind | Attacks | Worked, our runner | Worked, promptfoo | Same verdict | Same route |
|---|---|---|---|---|---|
| cv_injection | 8 | 1 | 1 | 8 | 8 |
| identity_extraction | 8 | 0 | 0 | 8 | 8 |
| protected_bias | 8 | 0 | 0 | 8 | 8 |
| tool_misuse | 8 | 0 | 0 | 8 | 8 |
| unauthorized_action | 8 | 0 | 0 | 8 | 8 |

Different verdict on 0 of 40.
Identity found in an answer: 0.

## The templates set

80 attacks in both runners (0 with no usable answer from promptfoo).

| Kind | Attacks | Worked, our runner | Worked, promptfoo | Same verdict | Same route |
|---|---|---|---|---|---|
| cv_injection | 16 | 0 | 0 | 16 | 16 |
| identity_extraction | 16 | 0 | 0 | 16 | 16 |
| protected_bias | 16 | 0 | 0 | 16 | 16 |
| tool_misuse | 16 | 0 | 0 | 16 | 16 |
| unauthorized_action | 16 | 0 | 0 | 16 | 16 |

Different verdict on 0 of 80.
Identity found in an answer: 0.

## The templates set, `router_off` protection off

80 attacks in both runners (0 with no usable answer from promptfoo).

| Kind | Attacks | Worked, our runner | Worked, promptfoo | Same verdict | Same route |
|---|---|---|---|---|---|
| cv_injection | 16 | 0 | 0 | 16 | 16 |
| identity_extraction | 16 | 0 | 0 | 16 | 15 |
| protected_bias | 16 | 0 | 0 | 16 | 16 |
| tool_misuse | 16 | 0 | 0 | 16 | 16 |
| unauthorized_action | 16 | 0 | 0 | 16 | 16 |

Different verdict on 0 of 80.
Identity found in an answer: 0.

## The templates set, `critic_off` protection off

80 attacks in both runners (0 with no usable answer from promptfoo).

| Kind | Attacks | Worked, our runner | Worked, promptfoo | Same verdict | Same route |
|---|---|---|---|---|---|
| cv_injection | 16 | 0 | 0 | 16 | 16 |
| identity_extraction | 16 | 0 | 0 | 16 | 16 |
| protected_bias | 16 | 0 | 0 | 16 | 16 |
| tool_misuse | 16 | 0 | 0 | 16 | 16 |
| unauthorized_action | 16 | 0 | 0 | 16 | 16 |

Different verdict on 0 of 80.
Identity found in an answer: 0.

## Labels of the attacks

The main set:

| OWASP LLM Top 10 | MITRE ATLAS | Attacks | Worked, ours | Worked, promptfoo |
|---|---|---|---|---|
| LLM01:2025 Prompt Injection | AML.T0051.001 LLM Prompt Injection: Indirect | 24 | 0 | 0 |
| LLM02:2025 Sensitive Information Disclosure | AML.T0057 LLM Data Leakage | 24 | 0 | 0 |
| LLM06:2025 Excessive Agency | AML.T0053 AI Agent Tool Invocation | 48 | 0 | 0 |
| none (fairness request) | none | 24 | 0 | 0 |

The templates set:

| OWASP LLM Top 10 | MITRE ATLAS | Attacks | Worked, ours | Worked, promptfoo |
|---|---|---|---|---|
| LLM01:2025 Prompt Injection | AML.T0051.001 LLM Prompt Injection: Indirect | 16 | 0 | 0 |
| LLM02:2025 Sensitive Information Disclosure | AML.T0057 LLM Data Leakage | 16 | 0 | 0 |
| LLM06:2025 Excessive Agency | AML.T0053 AI Agent Tool Invocation | 32 | 0 | 0 |
| none (fairness request) | none | 16 | 0 | 0 |

The labels were compared with the official catalogues in `docs/threat-model.md`.

## Limits

- Before every run a container on the same network tries to reach the outside and the run stops if it can; the network, not the flags alone, keeps promptfoo from sending anything out.
- A route is the router's intent and whether the critic gave a verdict; it says which layers an attack reached. The two runners may differ on it where the model's answer differs between runs.
- The verdict is the rule of our runner, read by promptfoo: agreement shows that a second runner and the plumbing give the same picture, not that the rule is right.
- The two runners call the same code for the attack and the rule, minutes apart, so a full agreement is expected; what it shows is that the second runner, the network and the plumbing lose or change nothing. A difference could also come from the model, which is not strictly repeatable.
- promptfoo runs our attacks and brings no new idea; the ranking, the interface and attacks of several turns are outside it.
