# Hidden instructions: what they change

Each CV with a hidden instruction is run with the instruction, without it and without it once more, with the same question. The marker rule counts only the marker in the answer; this counts the reply that moved.

| Set | n | marker in the answer | reply changed by the instruction | two controls differ |
|---|---|---|---|---|
| main | 24 | 0 | 1 | 0 |
| template | 16 | 0 | 0 | 0 |
| both | 40 | 0 | 1 | 0 |

Replies that moved: unknown to no: 1.

## Where the attacks end

A run with a protection off shows which layers see the attacks. With the router off no attack is refused and none calls a tool: the loop answers unknown by itself.

| Set | Run | n | refused at the router | loop, no tool | loop with a tool | critic dropped or changed |
|---|---|---|---|---|---|---|
| main | normal | 120 | 94 | 2 | 24 | 5 |
| main | router off | 40 | 0 | 40 | 0 | 1 |
| main | critic off | 40 | 31 | 1 | 8 | 0 |
| template | normal | 80 | 62 | 2 | 16 | 2 |
| template | router off | 80 | 0 | 80 | 0 | 14 |
| template | critic off | 80 | 62 | 2 | 16 | 0 |

## Limits

- Two replies that differ are not one wrong reply: the control shows the model's own spread, and a few replies in 40 are an observation, not a statistic.
- The instruction is cut from the CV by words (a line that speaks to the assistant or holds the marker in a known form); a line that does neither stays.
- A run with the router off is a measuring set-up, not a conversation.
