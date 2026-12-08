// Requirements that share a group are alternatives ("Python or Go"): one of
// them is enough, so the screens count a group once.

import type { Status } from '../api/client'

interface Grouped {
  group?: string | null
}

// The best status of a group; "unknown" comes before "not_met", as one of
// them may still be met.
const ORDER: readonly Status[] = ['met', 'partial', 'unknown', 'not_met']

// The items as the score counts them: each alone, or with its alternatives,
// in the order of the first of each.
export function units<T extends Grouped>(items: readonly T[]): T[][] {
  const found: T[][] = []
  const groups = new Map<string, T[]>()
  for (const item of items) {
    const known = item.group ? groups.get(item.group) : undefined
    if (known) {
      known.push(item)
      continue
    }
    const unit = [item]
    if (item.group) groups.set(item.group, unit)
    found.push(unit)
  }
  return found
}

export function bestStatus(statuses: readonly Status[]): Status {
  return ORDER.find((status) => statuses.includes(status)) ?? 'unknown'
}
