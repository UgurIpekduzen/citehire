// Example questions for the ask panel, made from the card in code: no model
// writes them. A requirement the judge left undecided for this candidate is
// what a person most likely wants to ask about, so those come first,
// required before preferred, and general questions fill the room left. The
// answer of the panel is yes, no or unknown, so every example is a yes or no
// question; one about years names the years the posting asks for, which the
// critic holds to the count of the CV.
import type { Judgement, Requirement } from '../api/client'

export type Example =
  | { kind: 'years'; skill: string; years: number }
  | { kind: 'skill'; skill: string }
  | { kind: 'fixed'; index: number }

export const MAX_EXAMPLES = 6
// General questions that fill the room the open requirements leave, and
// all of it when the card leaves nothing open.
const FIXED = 4

const ORDER: Record<string, number> = { unknown: 0, partial: 1, not_met: 2 }

export function examples(
  items: readonly Judgement[],
  requirements: readonly Requirement[],
): Example[] {
  const years = new Map(requirements.map((r) => [r.skill, r.min_years]))
  // One met alternative of a group is enough, so the others are not open.
  const metGroups = new Set(items.filter((i) => i.status === 'met' && i.group).map((i) => i.group))
  const open = items
    .filter((i) => i.status in ORDER && !(i.group && metGroups.has(i.group)))
    .map((item, place) => ({ item, place }))
    .sort(
      (a, b) =>
        Number(a.item.importance !== 'required') - Number(b.item.importance !== 'required') ||
        ORDER[a.item.status] - ORDER[b.item.status] ||
        a.place - b.place,
    )
    .slice(0, MAX_EXAMPLES)
    .map(({ item }): Example => {
      const asked = years.get(item.skill)
      return asked ? { kind: 'years', skill: item.skill, years: asked } : { kind: 'skill', skill: item.skill }
    })
  const fill = Math.min(FIXED, MAX_EXAMPLES - open.length)
  return [...open, ...Array.from({ length: fill }, (_, index): Example => ({ kind: 'fixed', index }))]
}
