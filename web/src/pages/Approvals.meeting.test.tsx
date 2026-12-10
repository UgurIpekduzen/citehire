import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { FakeApi, renderWithProviders } from '../test/render'
import { Approvals } from './Approvals'
import { Interviews } from './Interviews'

// Expectations written before the link was made: the approval queue shows
// no name (it decides blind); a sent invitation whose interview still stands
// leads to that interview on the interviews screen, where the name is shown;
// a request that waits and an invitation cancelled since have no such link;
// the interviews screen opens the box of the interview its address asks
// for, beside its meeting; a new time is asked in a window over the
// calendar that closes with Escape and asks nothing.

const DAY = 86_400_000

async function invitation(api: FakeApi, days: number) {
  return api.requestApproval({
    pseudonym: 'C-1001',
    reason: 'first interview',
    starts_at: new Date(Date.now() + days * DAY).toISOString(),
    minutes: 45,
    location: 'Room 4',
    online: false,
    language: 'en',
  })
}

async function sent(api: FakeApi) {
  const made = await invitation(api, 4)
  await api.decide(made.id, true, 'Reviewer')
  await api.sendInvitation(made.id)
  return made
}

const LINK = 'Open in Interviews'
const MOVE = 'Reschedule'

describe('the way from a request to its interview', () => {
  it('leads a sent invitation to its interview', async () => {
    const api = new FakeApi()
    const made = await sent(api)
    renderWithProviders(<Approvals api={api} />, { api, route: '/', role: 'manager' })
    const card = await screen.findByRole('article', { name: 'C-1001' })
    expect(within(card).getByRole('link', { name: LINK })).toHaveAttribute('href', `/interviews?open=${made.id}`)
  })

  it('offers no link to a request that waits', async () => {
    const api = new FakeApi()
    await invitation(api, 4)
    renderWithProviders(<Approvals api={api} />, { api, route: '/', role: 'manager' })
    const card = await screen.findByRole('article', { name: 'C-1001' })
    expect(within(card).queryByRole('link', { name: LINK })).not.toBeInTheDocument()
  })

  it('offers no link once the interview is cancelled', async () => {
    const api = new FakeApi()
    const made = await sent(api)
    const cancel = await api.requestCancel(made.id, 'recruiter')
    await api.decide(cancel.id, true, 'Reviewer')
    await api.sendInvitation(cancel.id)
    renderWithProviders(<Approvals api={api} />, { api, route: `/?request=${made.id}`, role: 'manager' })
    const card = await screen.findByRole('article', { name: 'C-1001' })
    expect(within(card).queryByRole('link', { name: LINK })).not.toBeInTheDocument()
  })

  it('opens the box of the interview its address asks for', async () => {
    const api = new FakeApi()
    const made = await sent(api)
    renderWithProviders(<Interviews api={api} />, { api, route: `/interviews?open=${made.id}`, role: 'recruiter' })
    const box = await screen.findByRole('dialog', { name: 'C-1001' })
    expect(within(box).getByRole('button', { name: MOVE })).toBeInTheDocument()
  })

  it('asks a new time in a window that closes', async () => {
    const api = new FakeApi()
    const made = await sent(api)
    renderWithProviders(<Interviews api={api} />, { api, route: `/interviews?open=${made.id}`, role: 'recruiter' })
    const user = userEvent.setup()
    const box = await screen.findByRole('dialog', { name: 'C-1001' })
    await user.click(within(box).getByRole('button', { name: MOVE }))
    const window = await screen.findByRole('dialog', { name: 'New Time for C-1001' })
    expect(within(window).getByRole('spinbutton')).toBeInTheDocument()
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(api.approvals).toHaveLength(1)
  })
})
