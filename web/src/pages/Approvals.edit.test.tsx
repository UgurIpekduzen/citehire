import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { FakeApi, renderWithProviders } from '../test/render'
import { Approvals } from './Approvals'

// Expectations written before the window was made: the recruiter changes an
// invitation that waits (time, length, place) in a window; the request is
// not written over, a new one waits in its place and is the one shown; the
// manager decides and gets no such button; a request already decided has
// none either.

const DAY = 86_400_000
const EDIT = 'Edit'

async function invitation(api: FakeApi) {
  return api.requestApproval({
    pseudonym: 'C-1001',
    reason: 'first interview',
    starts_at: new Date(Date.now() + 4 * DAY).toISOString(),
    minutes: 45,
    location: 'Room 4',
    online: false,
    language: 'en',
    requested_by: 'recruiter',
  })
}

describe('editing an invitation that waits', () => {
  it('puts the edited invitation in place of the old', async () => {
    const api = new FakeApi()
    const old = await invitation(api)
    const user = userEvent.setup()
    renderWithProviders(<Approvals api={api} />, { api, route: '/', role: 'recruiter' })
    const card = await screen.findByRole('article', { name: 'C-1001' })
    await user.click(within(card).getByRole('button', { name: EDIT }))
    const window = await screen.findByRole('dialog', { name: 'Edit the invitation for C-1001' })
    const minutes = within(window).getByRole('spinbutton')
    expect(minutes).toHaveValue(45)
    await user.clear(minutes)
    await user.type(minutes, '90')
    await user.click(within(window).getByRole('button', { name: 'Save the change' }))
    expect(await screen.findByText('The edited invitation for C-1001 is in the approval queue.')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    const made = api.approvals[api.approvals.length - 1]
    expect(made.id).not.toBe(old.id)
    expect([made.status, made.minutes, made.location]).toEqual(['pending', 90, 'Room 4'])
    expect([old.status, old.note]).toEqual(['rejected', `edited: see request ${made.id}`])
  })

  it('shows the old request as edited, with a way to the new', async () => {
    const api = new FakeApi()
    const old = await invitation(api)
    const made = await api.reviseRequest(old.id, {
      starts_at: old.starts_at,
      minutes: 90,
      location: 'Room 4',
      online: false,
      requested_by: 'recruiter',
    })
    const user = userEvent.setup()
    renderWithProviders(<Approvals api={api} />, { api, route: `/?request=${old.id}`, role: 'recruiter' })
    const card = await screen.findByRole('article', { name: 'C-1001' })
    expect(within(card).getByText('Edited')).toBeInTheDocument()
    expect(within(card).queryByText('Rejected')).not.toBeInTheDocument()
    expect(within(card).getByText(/a new request took its place/)).toBeInTheDocument()
    await user.click(within(card).getByRole('button', { name: 'Open the new request' }))
    const now = await screen.findByRole('article', { name: 'C-1001' })
    await within(now).findByText('Waiting for approval')
    expect(within(now).getByRole('button', { name: EDIT })).toBeInTheDocument()
    expect(made.minutes).toBe(90)
  })

  it('lists the edited request under a filter of its own', async () => {
    const api = new FakeApi()
    const old = await invitation(api)
    await api.reviseRequest(old.id, {
      starts_at: old.starts_at,
      minutes: 90,
      location: 'Room 4',
      online: false,
      requested_by: 'recruiter',
    })
    const user = userEvent.setup()
    renderWithProviders(<Approvals api={api} />, { api, route: '/', role: 'recruiter' })
    const filters = await screen.findByRole('group', { name: 'Filter the requests by state' })
    expect(within(filters).getByRole('button', { name: /^Rejected/ })).toHaveTextContent('0')
    await user.click(within(filters).getByRole('button', { name: /^Edited/ }))
    expect(await screen.findByRole('article', { name: 'C-1001' })).toHaveTextContent('Edited')
  })

  it('keeps the window open when the server refuses', async () => {
    const api = new FakeApi()
    await invitation(api)
    const user = userEvent.setup()
    renderWithProviders(<Approvals api={api} />, { api, route: '/', role: 'recruiter' })
    const card = await screen.findByRole('article', { name: 'C-1001' })
    await user.click(within(card).getByRole('button', { name: EDIT }))
    const window = await screen.findByRole('dialog')
    api.refuse = 'the meeting overlaps another interview'
    await user.click(within(window).getByRole('button', { name: 'Save the change' }))
    expect(await screen.findByText(/overlaps another interview/)).toBeInTheDocument()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(api.approvals).toHaveLength(1)
  })

  it('gives the manager no edit button', async () => {
    const api = new FakeApi()
    await invitation(api)
    renderWithProviders(<Approvals api={api} />, { api, route: '/', role: 'manager' })
    const card = await screen.findByRole('article', { name: 'C-1001' })
    expect(within(card).queryByRole('button', { name: EDIT })).not.toBeInTheDocument()
  })

  it('offers no edit once the request is decided', async () => {
    const api = new FakeApi()
    const made = await invitation(api)
    await api.decide(made.id, false, 'manager')
    renderWithProviders(<Approvals api={api} />, { api, route: '/', role: 'recruiter' })
    const card = await screen.findByRole('article', { name: 'C-1001' })
    expect(within(card).queryByRole('button', { name: EDIT })).not.toBeInTheDocument()
  })
})
