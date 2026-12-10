// The page of the approval list as GET /approvals/page makes it, for the
// stand-in API of the tests. It follows src/approval/queue.py: the filters,
// the counts, the opening filter and the 30 days of an old cancellation;
// a page is cut at its limit without completing a chain (the server's
// tests check that).
import type { Approval, ApprovalPage, ApprovalPageQuery, ApprovalState } from '../api/client'
import { cancelledAt, grouped, stateOf } from '../lib/queue'

export const KEEP_CANCELLED_DAYS = 30
const PAGE_SIZE = 30

function counted(approvals: readonly Approval[]): Record<ApprovalState, number> {
  const out: Record<ApprovalState, number> = { pending: 0, approved: 0, sent: 0, rejected: 0, edited: 0 }
  for (const approval of approvals) out[stateOf(approval)] += 1
  return out
}

export function pageOf(all: readonly Approval[], query: ApprovalPageQuery, now = Date.now()): ApprovalPage {
  const limit = now - KEEP_CANCELLED_DAYS * 86_400_000
  const old = new Set(
    all
      .filter((a) => {
        const at = cancelledAt(all, a)
        return at !== null && Date.parse(at) < limit
      })
      .map((a) => a.id),
  )
  const shown = query.oldCancels ? [...all] : all.filter((a) => !old.has(a.id))
  const counts = counted(shown)
  const state = query.state ?? (counts.pending > 0 ? 'pending' : counts.approved > 0 ? 'approved' : 'all')
  const entries = grouped(shown, state, query.candidate ?? '').flatMap((g) => g.items)
  const offset = query.offset ?? 0
  const end = Math.min(offset + (query.limit ?? PAGE_SIZE), entries.length)
  const items = entries.slice(offset, end)
  const linked =
    query.request != null && !items.some((a) => a.id === query.request)
      ? (all.find((a) => a.id === query.request) ?? null)
      : null
  const roots = new Set([...items, ...(linked ? [linked] : [])].map((a) => a.parent_id ?? a.id))
  return {
    state,
    items: items.map((a) => ({ ...a })),
    related: all.filter((a) => roots.has(a.parent_id ?? a.id)).map((a) => ({ ...a })),
    linked: linked ? { ...linked } : null,
    counts,
    groups: counted(entries),
    total: entries.length,
    hidden: old.size,
    hidden_days: KEEP_CANCELLED_DAYS,
    next_offset: end < entries.length ? end : null,
  }
}
