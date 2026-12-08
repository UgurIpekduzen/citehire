import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { Role } from '../role/context'
import { FakeApi, renderWithProviders } from '../test/render'
import { Approvals } from './Approvals'

// Expectations written before the page was changed: the list opens on what
// waits, the nearest meeting first, with that request open beside it; the
// filters count each state; the search keeps one code; the arrow keys move the
// request picked; the address names it; a request just decided stays open
// though it leaves the filter; a change that waits shows the steps of its
// interview, closed, and an invitation shows none; on a phone the request has
// a way back to the list; a new proposal is made in a side panel and is then
// the request open. Added later, before the page knew of it: the invitation of
// an interview cancelled since says so, and an interview cancelled more than
// 30 days before is left out of the list but still opens from a link. The
// filters, counts and pages are the server's (GET /approvals/page); the
// stand-in API makes them as src/approval/queue.py does.

const DAY = 86_400_000
const at = (days: number) => new Date(Date.now() + days * DAY).toISOString()

async function propose(api: FakeApi, pseudonym: string, days: number) {
  return api.requestApproval({
    pseudonym,
    reason: 'first interview',
    starts_at: at(days),
    minutes: 45,
    location: 'Room 4',
    online: false,
    language: 'en',
  })
}

async function setup(prepare: (api: FakeApi) => Promise<unknown>, route = '/', role: Role = 'manager') {
  const api = new FakeApi()
  await prepare(api)
  renderWithProviders(<Approvals api={api} />, { api, route, role })
  return { api, user: userEvent.setup() }
}

const list = () => screen.getByRole('region', { name: 'Requests' })
const codes = () =>
  within(list())
    .getAllByRole('button', { name: /^C-\d+/ })
    .map((item) => item.querySelector('.mono')?.textContent)
const open = () => screen.getByRole('article').getAttribute('aria-label')

describe('the list of the approval queue', () => {
  it('opens on the waiting request with the nearest meeting', async () => {
    await setup(async (a) => {
      await propose(a, 'C-1001', 9)
      await propose(a, 'C-1002', 4)
    })
    await screen.findByRole('article')
    expect(open()).toBe('C-1002')
    expect(codes()).toEqual(['C-1002', 'C-1001'])
    expect(screen.getByRole('button', { name: 'Waiting 2' })).toHaveAttribute('aria-pressed', 'true')
    expect(within(list()).getByRole('button', { name: /^C-1002/ })).toHaveAttribute('aria-current', 'true')
  })

  it('counts each state and keeps one with its filter', async () => {
    const { user } = await setup(async (a) => {
      await propose(a, 'C-1001', 4)
      await propose(a, 'C-1002', 5)
      await propose(a, 'C-1003', 6)
      await a.decide(2, true, 'x')
      await a.sendInvitation(2)
      await a.decide(3, false, 'x')
    })
    await screen.findByRole('article')
    expect(screen.getByRole('button', { name: 'Sent 1' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Rejected 1' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'All 3' })).toBeInTheDocument()
    // Nothing approved waits to be sent again: that filter is not offered.
    expect(screen.queryByRole('button', { name: /^Not sent yet/ })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Sent 1' }))
    expect(codes()).toEqual(['C-1002'])
    expect(open()).toBe('C-1002')
  })

  it('keeps the requests of one code and says when none match', async () => {
    const { user } = await setup(async (a) => {
      await propose(a, 'C-1001', 4)
      await propose(a, 'C-1002', 5)
    })
    const search = await screen.findByRole('searchbox', { name: 'Search the requests by candidate code' })
    await user.type(search, 'c-1002')
    expect(codes()).toEqual(['C-1002'])
    // The request open is one the list shows.
    expect(open()).toBe('C-1002')
    await user.clear(search)
    await user.type(search, 'zz')
    expect(within(list()).getByText('No request matches this filter.')).toBeInTheDocument()
  })

  it('moves the request open with the arrow keys', async () => {
    const { user } = await setup(async (a) => {
      await propose(a, 'C-1001', 4)
      await propose(a, 'C-1002', 5)
      await propose(a, 'C-1003', 6)
    })
    await screen.findByRole('article')
    within(list()).getByRole('button', { name: /^C-1001/ }).focus()
    await user.keyboard('{ArrowDown}')
    expect(open()).toBe('C-1002')
    expect(within(list()).getByRole('button', { name: /^C-1002/ })).toHaveFocus()
    await user.keyboard('{End}')
    expect(open()).toBe('C-1003')
    await user.keyboard('{ArrowDown}')
    expect(open()).toBe('C-1003')
    await user.keyboard('{Home}')
    expect(open()).toBe('C-1001')
  })

  it('lets the Tab key reach only the request open', async () => {
    await setup(async (a) => {
      await propose(a, 'C-1001', 4)
      await propose(a, 'C-1002', 5)
    })
    await screen.findByRole('article')
    const items = within(list()).getAllByRole('button', { name: /^C-\d+/ })
    expect(items.map((item) => item.tabIndex)).toEqual([0, -1])
  })

  it('opens the request the address names', async () => {
    await setup(async (a) => {
      await propose(a, 'C-1001', 4)
      await propose(a, 'C-1002', 5)
    }, '/?request=2')
    await screen.findByRole('article')
    expect(open()).toBe('C-1002')
  })

  it('keeps a request open after it leaves the filter', async () => {
    const { api, user } = await setup(async (a) => {
      await propose(a, 'C-1001', 4)
      await propose(a, 'C-1002', 5)
    })
    const card = await screen.findByRole('article', { name: 'C-1001' })
    await user.click(within(card).getByRole('button', { name: 'Approve and send' }))
    await waitFor(() => expect(api.sends).toEqual([1]))
    expect(await within(screen.getByRole('article')).findByText('Sent', { selector: '.chip' })).toBeInTheDocument()
    expect(open()).toBe('C-1001')
    // The list of what waits holds the other one only.
    expect(codes()).toEqual(['C-1002'])
  })

  it('shows the steps of an interview under a change', async () => {
    const { user } = await setup(async (a) => {
      await propose(a, 'C-1001', 4)
      await a.decide(1, true, 'Selin')
      await a.sendInvitation(1)
      await a.requestReschedule(1, { starts_at: at(6), minutes: 30, location: 'B', online: false })
    })
    const card = await screen.findByRole('article', { name: 'C-1001' })
    expect(within(card).getByText('Reschedule', { selector: '.chip' })).toBeInTheDocument()
    // Closed at first: the letter stays in sight.
    const box = within(card).getByText('Steps of this interview · 4').closest('details')!
    expect(box).not.toHaveAttribute('open')
    await user.click(within(card).getByText('Steps of this interview · 4'))
    expect(box).toHaveAttribute('open')
    // The order of the steps is checked with the times in lib/queue.test.ts;
    // the fake API's clock does not keep it.
    const steps = within(box).getAllByRole('listitem').map((item) => item.textContent ?? '')
    for (const step of [
      /An interview was proposed for C-1001/,
      /C-1001 approved · Selin/,
      /Invitation sent for C-1001/,
      /A reschedule was proposed for C-1001/,
    ]) {
      expect(steps.filter((text) => step.test(text)), String(step)).toHaveLength(1)
    }
  })

  it('shows no steps on an invitation', async () => {
    const { user } = await setup(async (a) => {
      await propose(a, 'C-1001', 4)
      await a.decide(1, true, 'Selin')
      await a.sendInvitation(1)
      await propose(a, 'C-1002', 5)
    })
    expect(await screen.findByRole('article', { name: 'C-1002' })).toBeInTheDocument()
    expect(screen.queryByText(/Steps of this interview/)).not.toBeInTheDocument()
    // A sent invitation neither: its steps are in the queue.
    await user.click(screen.getByRole('button', { name: 'Sent 1' }))
    expect(await screen.findByRole('article', { name: 'C-1001' })).toBeInTheDocument()
    expect(screen.queryByText(/Steps of this interview/)).not.toBeInTheDocument()
  })

  it('shows no steps on a change already sent', async () => {
    await setup(async (a) => {
      await propose(a, 'C-1001', 4)
      await a.decide(1, true, 'Selin')
      await a.sendInvitation(1)
      await a.requestReschedule(1, { starts_at: at(6), minutes: 30, location: 'B', online: false })
      await a.decide(2, true, 'Selin')
      await a.sendInvitation(2)
    }, '/?request=2')
    const card = await screen.findByRole('article', { name: 'C-1001' })
    expect(within(card).getByText('Reschedule', { selector: '.chip' })).toBeInTheDocument()
    expect(within(card).queryByText(/Steps of this interview/)).not.toBeInTheDocument()
  })

  it('goes back to the list from a request on a phone', async () => {
    const { user } = await setup(async (a) => {
      await propose(a, 'C-1001', 4)
    })
    await screen.findByRole('article')
    const split = list().parentElement!
    expect(split).not.toHaveAttribute('data-chosen')
    await user.click(within(list()).getByRole('button', { name: /^C-1001/ }))
    expect(split).toHaveAttribute('data-chosen', 'true')
    await user.click(screen.getByRole('button', { name: '← Back to the list' }))
    expect(split).not.toHaveAttribute('data-chosen')
  })
})

// An interview of C-1001 invited and then cancelled, the cancellation sent
// the given number of days ago (the fake API's own date would age), and a
// proposal of C-1002 that waits.
async function cancelled(api: FakeApi, daysAgo: number) {
  await propose(api, 'C-1001', 4)
  await api.decide(1, true, 'Selin')
  await api.sendInvitation(1)
  await api.requestCancel(1)
  await api.decide(2, true, 'Selin')
  await api.sendInvitation(2)
  api.approvals[1].completed_at = at(-daysAgo)
  await propose(api, 'C-1002', 5)
}

describe('a cancelled interview in the queue', () => {
  it('marks the invitation of a cancelled interview', async () => {
    const { user } = await setup((a) => cancelled(a, 2))
    await screen.findByRole('article')
    await user.click(screen.getByRole('button', { name: 'Sent 2' }))
    const rows = within(list()).getAllByRole('button', { name: /^C-1001/ })
    const marked = rows.map((row) => within(row).queryByText('Cancelled later') !== null)
    // The invitation (older, listed last) is marked; the cancel is not.
    expect(marked).toEqual([false, true])
    await user.click(rows[1])
    const card = screen.getByRole('article', { name: 'C-1001' })
    expect(within(card).getByText(/This interview was cancelled on/)).toBeInTheDocument()
  })

  it('leaves out one cancelled over 30 days ago', async () => {
    await setup((a) => cancelled(a, 31))
    await screen.findByRole('article')
    expect(screen.getByRole('button', { name: 'All 1' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Sent/ })).toHaveTextContent('Sent 0')
    expect(screen.getByText(/2 records of interviews cancelled more than 30 days ago/)).toBeInTheDocument()
  })

  it('opens a request left out when a link names it', async () => {
    await setup((a) => cancelled(a, 31), '/?request=1')
    const card = await screen.findByRole('article', { name: 'C-1001' })
    expect(within(card).getByText(/This interview was cancelled on/)).toBeInTheDocument()
  })
})

describe('the list in pages', () => {
  // Expectations written before the paging was built: the page asks the
  // server for one page and never for every request; a list longer than a
  // page ends with how many are shown and a button for the rest; a link to a
  // request the page lacks puts it on top under its own heading; the old
  // cancellations are shown and hidden from the line that counts them.

  it('reads a page, not every request', async () => {
    const { api } = await setup(async (a) => {
      await propose(a, 'C-1001', 4)
    })
    const every = vi.spyOn(api, 'listApprovals')
    await screen.findByRole('article')
    expect(api.pageCalls).toBeGreaterThan(0)
    expect(every).not.toHaveBeenCalled()
  })

  it('shows more at the end of a long list', async () => {
    const { user } = await setup(async (a) => {
      for (let n = 0; n < 35; n += 1) await propose(a, `C-${2000 + n}`, 4 + n / 100)
    })
    await screen.findByRole('article')
    expect(codes()).toHaveLength(30)
    expect(screen.getByText('Showing 30 of 35')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Waiting 35' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Show 5 more' }))
    await waitFor(() => expect(codes()).toHaveLength(35))
    expect(codes()[34]).toBe('C-2034')
    expect(screen.queryByRole('button', { name: /more$/ })).not.toBeInTheDocument()
  })

  it('puts a linked request on top of the list', async () => {
    await setup((a) => cancelled(a, 31), '/?request=1')
    await screen.findByRole('article', { name: 'C-1001' })
    const top = within(list()).getByRole('group', { name: 'Opened by a link' })
    expect(within(top).getByRole('button', { name: /^C-1001/ })).toHaveAttribute('aria-current', 'true')
  })

  it('shows and hides the old cancellations', async () => {
    const { user } = await setup((a) => cancelled(a, 31))
    await screen.findByRole('article')
    expect(screen.getByRole('button', { name: 'All 1' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Show' }))
    expect(await screen.findByRole('button', { name: 'All 3' })).toBeInTheDocument()
    expect(screen.getByText(/are shown too/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Hide' }))
    expect(await screen.findByRole('button', { name: 'All 1' })).toBeInTheDocument()
  })
})

describe('a new proposal in its side panel', () => {
  it('queues the proposal and opens it', async () => {
    const { api, user } = await setup(async (a) => {
      await a.uploadCv('CV text of one candidate')
      await propose(a, 'C-1001', 4)
    }, '/', 'recruiter')
    await screen.findByRole('article')
    await user.click(screen.getByRole('button', { name: 'New interview proposal' }))
    const panel = screen.getByRole('dialog', { name: 'New Interview Proposal' })
    await user.selectOptions(within(panel).getByLabelText('Candidate'), 'C-1000')
    await user.click(within(panel).getByRole('checkbox', { name: /Online interview/ }))
    await user.click(within(panel).getByRole('button', { name: 'Add the proposal to the queue' }))
    expect(await screen.findByText('The proposal for C-1000 is in the queue.')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(api.approvals).toHaveLength(2)
    expect(open()).toBe('C-1000')
  })

  it('keeps the panel open with the reason of a refusal', async () => {
    const { api, user } = await setup(async (a) => {
      await a.uploadCv('CV text of one candidate')
    }, '/', 'recruiter')
    api.requestApproval = async () => {
      throw new Error('the time is outside the working hours')
    }
    await user.click(await screen.findByRole('button', { name: 'New interview proposal' }))
    const panel = screen.getByRole('dialog', { name: 'New Interview Proposal' })
    await user.selectOptions(within(panel).getByLabelText('Candidate'), 'C-1000')
    await user.click(within(panel).getByRole('button', { name: 'Add the proposal to the queue' }))
    expect(await within(panel).findByRole('alert')).toHaveTextContent(/outside the working hours/)
    expect(screen.getByRole('dialog', { name: 'New Interview Proposal' })).toBeInTheDocument()
  })
})
