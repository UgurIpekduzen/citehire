import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { FakeApi, renderWithProviders } from '../test/render'
import { Approvals } from './Approvals'

const START = new Date(Date.now() + 3 * 86_400_000).toISOString()

const PROPOSAL = {
  pseudonym: 'C-1001',
  reason: 'first interview',
  starts_at: START,
  minutes: 45,
  location: 'Room 4',
  online: false,
  language: 'en',
}

async function propose(api: FakeApi, pseudonym = 'C-1001', language = 'en') {
  return api.requestApproval({ ...PROPOSAL, pseudonym, language })
}

// `as` is the person of the team picked in the top bar (kept for the tab);
// null: no one is picked.
async function setup(
  prepare?: (api: FakeApi) => Promise<unknown>,
  options: { token?: string | null; lang?: 'tr' | 'en'; route?: string; as?: string | null } = {},
) {
  const { as = 'Mert', ...rest } = options
  if (as === null) window.sessionStorage.removeItem('citehire.approver')
  else window.sessionStorage.setItem('citehire.approver', as)
  const api = new FakeApi()
  await prepare?.(api)
  renderWithProviders(<Approvals api={api} />, { ...rest, api })
  return { api, user: userEvent.setup() }
}

// How often the start of a meeting is written in its time line.
function startsShown(text: string, startsAt: string): number {
  const start = new Intl.DateTimeFormat('en', { hour: '2-digit', minute: '2-digit' }).format(
    new Date(startsAt),
  )
  return text.split(start).length - 1
}

describe('the time of a request', () => {
  it('writes the day, then the hours once: the start is not shown twice', async () => {
    await setup(propose)
    const card = await screen.findByRole('article', { name: 'C-1001' })
    const line = card.querySelector('.box-text.strong')?.textContent ?? ''
    expect(line).toMatch(/^[A-Za-z]+, [A-Za-z]+ \d+ · \d{2}:\d{2} [AP]M–\d{2}:\d{2} [AP]M$/)
    expect(startsShown(line, START)).toBe(1)
  })
})

describe('the approval queue without a key', () => {
  it('asks for the API key and calls nothing', async () => {
    const { api } = await setup(undefined, { token: null })
    expect(screen.getByText('API Key Required')).toBeInTheDocument()
    expect(screen.getByLabelText('API key')).toHaveAttribute('type', 'password')
    expect(api.approvals).toHaveLength(0)
    expect(screen.queryByRole('button', { name: 'Audit log' })).not.toBeInTheDocument()
  })

  it('takes the key and then shows the queue', async () => {
    const { user } = await setup(propose, { token: null })
    await user.type(screen.getByLabelText('API key'), 'a-secret-key')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByRole('button', { name: 'Audit log' })).toBeInTheDocument()
    // The key is not on the page.
    expect(document.body.textContent).not.toContain('a-secret-key')
  })

  it('forgets a key the API does not accept and says so', async () => {
    const { api } = await setup(async (a) => {
      a.unauthorized = true
    })
    expect(await screen.findByText('The API key was not accepted. Enter the right value.')).toBeInTheDocument()
    expect(api.approvals).toHaveLength(0)
    expect(screen.getByLabelText('API key')).toBeInTheDocument()
  })
})

describe('the approval queue', () => {
  it('lists the proposals with the time, the place and the preview, and no identity', async () => {
    await setup(propose)
    const card = await screen.findByRole('article', { name: 'C-1001' })
    expect(within(card).getByText('Waiting for your approval')).toBeInTheDocument()
    expect(within(card).getByText('First interview')).toBeInTheDocument()
    expect(within(card).getByText('Place: Room 4')).toBeInTheDocument()
    expect(await within(card).findByText('Subject: Invitation to a first interview')).toBeInTheDocument()
    expect(within(card).getByText(/Hello \[candidate name\]/)).toBeInTheDocument()
    expect(within(card).getByText('invitation.ics')).toBeInTheDocument()
    expect(
      within(card).getByText('The identity is opened only when the invitation is sent, and is never shown on screen.'),
    ).toBeInTheDocument()
  })

  it('says the queue is empty', async () => {
    await setup()
    expect(await screen.findByText('There are no proposals in the queue.')).toBeInTheDocument()
  })

  it('asks who decides before any decision', async () => {
    const { api, user } = await setup(propose, { as: null })
    await user.click(await screen.findByRole('button', { name: 'Approve and send' }))
    expect(await screen.findAllByText('Pick who you are in the top bar to decide or ask.')).not.toHaveLength(0)
    expect(api.decisions).toHaveLength(0)
    expect(api.sends).toHaveLength(0)
  })

  it('approves in the name given and sends once, then shows it as sent', async () => {
    const { api, user } = await setup(propose)
    await user.click(await screen.findByRole('button', { name: 'Approve and send' }))
    await waitFor(() => expect(api.sends).toEqual([1]))
    expect(api.decisions).toEqual([[1, true, 'Mert']])
    const card = await screen.findByRole('article', { name: 'C-1001' })
    expect(await within(card).findByText('Sent')).toBeInTheDocument()
    expect(
      within(card).getByText('The identity was opened at this step and the invitation was sent. The value is not shown on screen.'),
    ).toBeInTheDocument()
    expect(within(card).queryByRole('button', { name: 'Approve and send' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Audit log' }))
    expect(await screen.findByText('Invitations sent: 1')).toBeInTheDocument()
  })

  it('rejects without sending anything', async () => {
    const { api, user } = await setup(propose)
    await user.click(await screen.findByRole('button', { name: 'Reject' }))
    const card = await screen.findByRole('article', { name: 'C-1001' })
    expect(await within(card).findByText('Rejected', { selector: '.chip' })).toBeInTheDocument()
    expect(api.decisions).toEqual([[1, false, 'Mert']])
    expect(api.sends).toHaveLength(0)
    expect(within(card).getByText('Rejected: the identity was not opened.')).toBeInTheDocument()
  })

  it('keeps an approved request that could not be sent, and sends it again on the same approval', async () => {
    const { api, user } = await setup(async (a) => {
      await propose(a)
      a.sendFails = true
    })
    await user.click(await screen.findByRole('button', { name: 'Approve and send' }))
    expect(await screen.findByText(/Approved, but the invitation could not be sent/)).toBeInTheDocument()
    const card = screen.getByRole('article', { name: 'C-1001' })
    expect(within(card).getByText('Approved · not sent')).toBeInTheDocument()
    api.sendFails = false
    await user.click(within(card).getByRole('button', { name: 'Send again' }))
    expect(await within(card).findByText('Sent')).toBeInTheDocument()
    // One decision, two tries to send.
    expect(api.decisions).toHaveLength(1)
    expect(api.sends).toEqual([1, 1])
  })

  it('opens the audit log in a side panel and closes it again', async () => {
    const { user } = await setup(async (a) => {
      await propose(a, 'C-1001')
    })
    expect(screen.queryByRole('dialog', { name: 'Audit Log' })).not.toBeInTheDocument()
    await user.click(await screen.findByRole('button', { name: 'Audit log' }))
    expect(screen.getByRole('dialog', { name: 'Audit Log' })).toBeInTheDocument()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog', { name: 'Audit Log' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Audit log' }))
    await user.click(screen.getByTestId('backdrop'))
    expect(screen.queryByRole('dialog', { name: 'Audit Log' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Audit log' }))
    await user.click(screen.getByRole('button', { name: 'Close' }))
    expect(screen.queryByRole('dialog', { name: 'Audit Log' })).not.toBeInTheDocument()
  })

  it('writes the audit log from the records, newest first, and counts what was sent', async () => {
    const { user } = await setup(async (a) => {
      await propose(a, 'C-1001')
      await propose(a, 'C-1002')
    })
    const first = await screen.findByRole('article', { name: 'C-1001' })
    await user.click(within(first).getByRole('button', { name: 'Approve and send' }))
    await within(first).findByText('Sent', { selector: '.chip' })
    await user.click(screen.getByRole('button', { name: 'Audit log' }))
    const log = screen.getByRole('dialog', { name: 'Audit Log' })
    expect(within(log).getByText(/Invitation sent for C-1001 · identity opened/)).toBeInTheDocument()
    expect(within(log).getByText(/C-1001 approved · Mert/)).toBeInTheDocument()
    expect(within(log).getAllByText(/An interview was proposed for C-100\d/)).toHaveLength(2)
    expect(within(log).getByText('Invitations sent: 1')).toBeInTheDocument()
    expect(within(log).getByText(/no action without an approval/)).toBeInTheDocument()
    expect(within(log).getByText(/cannot send e-mail or write to a calendar/)).toBeInTheDocument()
    expect(within(log).getByText('4 entries')).toBeInTheDocument()
  })

  it('keeps the entries of one candidate code', async () => {
    const { user } = await setup(async (a) => {
      await propose(a, 'C-1001')
      await propose(a, 'C-1002')
    })
    await user.click(await screen.findByRole('button', { name: 'Audit log' }))
    const log = screen.getByRole('dialog', { name: 'Audit Log' })
    await user.type(within(log).getByRole('searchbox', { name: 'Filter by candidate code' }), '1002')
    expect(within(log).getAllByText(/An interview was proposed for/)).toHaveLength(1)
    expect(within(log).getByText(/proposed for C-1002/)).toBeInTheDocument()
    expect(within(log).getByText('Showing 1 of 2 entries')).toBeInTheDocument()
    await user.clear(within(log).getByRole('searchbox'))
    await user.type(within(log).getByRole('searchbox'), 'zz')
    expect(within(log).getByText('No entry matches this code.')).toBeInTheDocument()
  })

  it('goes to the request of an entry and lights it', async () => {
    const { user } = await setup(async (a) => {
      await propose(a, 'C-1001')
      await propose(a, 'C-1002')
    })
    await user.click(await screen.findByRole('button', { name: 'Audit log' }))
    const log = screen.getByRole('dialog', { name: 'Audit Log' })
    await user.click(within(log).getByText(/proposed for C-1001/))
    expect(screen.queryByRole('dialog', { name: 'Audit Log' })).not.toBeInTheDocument()
    const card = screen.getByRole('article', { name: 'C-1001' })
    await waitFor(() => expect(card).toHaveFocus())
    expect(card).toHaveClass('flash')
  })

  it('warns when the record check finds a violation', async () => {
    const api = new FakeApi()
    await propose(api)
    api.readAudit = async () => ({
      requests: 1,
      carried_out: 0,
      openings: 1,
      violations: 1,
      warnings: 0,
      unapproved: 1,
    })
    window.sessionStorage.setItem('citehire.approver', 'Mert')
    renderWithProviders(<Approvals api={api} />, { api })
    const user = userEvent.setup()
    // Seen with the panel closed, on its button.
    const open = await screen.findByRole('button', { name: /Audit log/ })
    expect(await within(open).findByText('1 violations')).toBeInTheDocument()
    await user.click(open)
    expect(
      within(screen.getByRole('dialog', { name: 'Audit Log' })).getByText(
        /The record audit found 1 violations \(1 actions without an approval\)/,
      ),
    ).toBeInTheDocument()
  })

  it('shows no violation mark when the records hold', async () => {
    await setup(propose)
    const open = await screen.findByRole('button', { name: 'Audit log' })
    expect(within(open).queryByText(/violations/)).not.toBeInTheDocument()
  })

  it('puts waiting proposals before the finished ones', async () => {
    const { api, user } = await setup(async (a) => {
      await propose(a, 'C-1001')
      await propose(a, 'C-1002')
      await a.decide(1, false, 'x')
    })
    await user.click(await screen.findByRole('button', { name: /^All/ }))
    const list = screen.getByRole('region', { name: 'Requests' })
    const order = within(list)
      .getAllByRole('button', { name: /^C-\d+/ })
      .map((item) => item.querySelector('.mono')?.textContent)
    expect(order).toEqual(['C-1002', 'C-1001'])
    expect(api.approvals).toHaveLength(2)
  })

  it('says who decides, the person of the top bar', async () => {
    await setup(propose)
    expect(await screen.findByText('You decide as Mert (Hiring manager).')).toBeInTheDocument()
  })

  it('keeps the asker from deciding their own request', async () => {
    const { api } = await setup((a) => a.requestApproval({ ...PROPOSAL, requested_by: 'Mert' }))
    const card = await screen.findByRole('article', { name: 'C-1001' })
    expect(within(card).getByRole('button', { name: 'Approve and send' })).toBeDisabled()
    expect(within(card).getByRole('button', { name: 'Reject' })).toBeDisabled()
    expect(within(card).getByText('You asked for this; another person of the team decides it.')).toBeInTheDocument()
    expect(api.decisions).toHaveLength(0)
  })
})

describe('a new proposal', () => {
  it('opens with the candidate of the card and queues the proposal', async () => {
    const { api, user } = await setup(
      async (a) => {
        await a.uploadCv('CV text of one candidate')
      },
      { route: '/?candidate=C-1000' },
    )
    expect(await screen.findByRole('heading', { name: 'New Interview Proposal' })).toBeInTheDocument()
    await waitFor(() =>
      expect(screen.getByLabelText('Candidate')).toHaveValue('C-1000'),
    )
    await user.type(screen.getByLabelText('Place (optional)'), 'Room 9')
    await user.click(screen.getByRole('button', { name: 'Add the proposal to the queue' }))
    expect(await screen.findByText('The proposal for C-1000 is in the queue.')).toBeInTheDocument()
    expect(api.approvals).toHaveLength(1)
    expect(api.approvals[0]).toMatchObject({
      pseudonym: 'C-1000',
      reason: 'first interview',
      minutes: 45,
      location: 'Room 9',
      language: 'en',
      requested_by: 'Mert',
    })
    expect(new Date(api.approvals[0].starts_at).getTime()).toBeGreaterThan(Date.now())
  })

  it('asks for an online meeting by default and sends no place', async () => {
    const { api, user } = await setup(
      async (a) => {
        await a.uploadCv('CV text of one candidate')
      },
      { route: '/?candidate=C-1000' },
    )
    const online = await screen.findByRole('checkbox', {
      name: 'Online interview: the address is made for you',
    })
    expect(online).toBeChecked()
    await user.click(screen.getByRole('button', { name: 'Add the proposal to the queue' }))
    await screen.findByText('The proposal for C-1000 is in the queue.')
    expect(api.approvals[0].location).toMatch(/^https:\/\/meet\.jit\.si\//)
    // The queue shows the address as a link that opens in a new tab.
    const link = await screen.findByRole('link', { name: /^https:\/\/meet\.jit\.si\// })
    expect(link).toHaveAttribute('target', '_blank')
    expect(link).toHaveAttribute('rel', expect.stringContaining('noopener'))
  })

  it('sends no address when the online meeting is switched off', async () => {
    const { api, user } = await setup(
      async (a) => {
        await a.uploadCv('CV text of one candidate')
      },
      { route: '/?candidate=C-1000' },
    )
    await user.click(
      await screen.findByRole('checkbox', { name: 'Online interview: the address is made for you' }),
    )
    await user.click(screen.getByRole('button', { name: 'Add the proposal to the queue' }))
    await screen.findByText('The proposal for C-1000 is in the queue.')
    expect(api.approvals[0].location).toBe('')
  })

  it('shows a room on our own server as text, not as a link', async () => {
    const api = new FakeApi()
    api.server = 'https://meet.example.test:8443'
    await api.uploadCv('CV text of one candidate')
    await api.requestApproval({
      pseudonym: 'C-1000',
      reason: 'first interview',
      starts_at: START,
      minutes: 45,
      location: '',
      online: true,
      language: 'en',
    })
    renderWithProviders(<Approvals api={api} />)
    expect(await screen.findByText(/on our own server, a separate link/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /meet\.example/ })).not.toBeInTheDocument()
  })

  it('says so when the pool is empty', async () => {
    await setup(undefined, { route: '/?candidate=C-1' })
    expect(await screen.findByText('There are no candidates in the pool: add CVs first.')).toBeInTheDocument()
  })
})

describe('the approval queue in Turkish', () => {
  it('is written in Turkish too', async () => {
    const { user } = await setup(async (a) => propose(a, 'C-1001', 'tr'), { lang: 'tr' })
    const card = await screen.findByRole('article', { name: 'C-1001' })
    expect(within(card).getByText('Onayınızı bekliyor')).toBeInTheDocument()
    expect(within(card).getByText('İlk görüşme')).toBeInTheDocument()
    expect(await within(card).findByText('Konu: ilk görüşme daveti')).toBeInTheDocument()
    expect(within(card).getByRole('button', { name: 'Onaylayın ve gönderin' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Denetim kaydı' })).toBeInTheDocument()
    await user.click(within(card).getByRole('button', { name: 'Reddedin' }))
    expect(await within(card).findByText('Reddedildi', { selector: '.chip' })).toBeInTheDocument()
  })
})

describe('the suggested time of a new proposal', () => {
  const DAY = 86_400_000
  const localOf = (iso: string) => {
    const d = new Date(iso)
    const pad = (n: number) => String(n).padStart(2, '0')
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
  }

  // A candidate to propose to, so the form can be opened.
  async function withPool(api: FakeApi) {
    await api.uploadCv('Backend developer with Python.')
  }

  async function openForm(user: ReturnType<typeof userEvent.setup>) {
    await user.click(await screen.findByRole('button', { name: 'New interview proposal' }))
    return screen.findByRole('form', { name: 'New Interview Proposal' })
  }

  it('asks the server by itself when the form opens, for at least the notice, and fills the start', async () => {
    const answer = new Date(Date.now() + 4 * DAY).toISOString()
    const { api, user } = await setup(async (a) => {
      await withPool(a)
      a.suggestion = answer
    })
    const form = await openForm(user)
    await waitFor(() => expect(within(form).getByLabelText('Start')).toHaveValue(localOf(answer)))
    expect(api.suggests[0]).toMatchObject({ minutes: 45, min_days: 3 })
    expect(new Date(api.suggests[0].starts_at).getTime()).toBeGreaterThanOrEqual(Date.now() + 3 * DAY - 60_000)
    expect(within(form).getByText(/This time was suggested: at least 3 days ahead/)).toBeInTheDocument()
  })

  it('leaves a start at least three days ahead when the server has no time to give', async () => {
    const { api, user } = await setup(withPool)
    const form = await openForm(user)
    await waitFor(() => expect(api.suggests).toHaveLength(1))
    const value = (within(form).getByLabelText('Start') as HTMLInputElement).value
    expect(new Date(value).getTime()).toBeGreaterThanOrEqual(Date.now() + 3 * DAY - 60_000)
    expect(within(form).queryByText(/This time was suggested/)).not.toBeInTheDocument()
  })

  it('does not overwrite a start the person has typed meanwhile', async () => {
    let release: () => void = () => {}
    const late = new Promise<void>((resolve) => (release = resolve))
    const answer = new Date(Date.now() + 5 * DAY).toISOString()
    const { api, user } = await setup(withPool)
    api.suggestSlot = async () => {
      await late
      return { starts_at: answer }
    }
    const form = await openForm(user)
    const start = within(form).getByLabelText('Start')
    await user.clear(start)
    await user.type(start, '2031-05-06T14:30')
    release()
    await waitFor(() => expect(within(form).queryByText(/This time was suggested/)).not.toBeInTheDocument())
    expect(start).toHaveValue('2031-05-06T14:30')
  })

  it('asks again for the notice when the nearest free time button is pressed', async () => {
    const { api, user } = await setup(withPool)
    const form = await openForm(user)
    await waitFor(() => expect(api.suggests).toHaveLength(1))
    await user.click(within(form).getByRole('button', { name: 'Find the nearest free time' }))
    await waitFor(() => expect(api.suggests).toHaveLength(2))
    expect(api.suggests[1]).toMatchObject({ min_days: 3 })
  })

  it('turns the online box off and says why when no server is set', async () => {
    const { user } = await setup(async (a) => {
      await withPool(a)
      a.schedule.online_meetings = false
    })
    const form = await openForm(user)
    const box = within(form).getByRole('checkbox', { name: 'Online interview: the address is made for you' })
    await waitFor(() => expect(box).toBeDisabled())
    expect(box).not.toBeChecked()
    expect(within(form).getByText(/Online interviews are off/)).toBeInTheDocument()
  })

  it('asks only once for each opening of the form', async () => {
    const { api, user } = await setup(withPool)
    await openForm(user)
    await waitFor(() => expect(api.suggests).toHaveLength(1))
    await user.click(screen.getByRole('button', { name: 'Close' }))
    await user.click(screen.getByRole('button', { name: 'New interview proposal' })) // opens again
    await waitFor(() => expect(api.suggests).toHaveLength(2))
  })
})
