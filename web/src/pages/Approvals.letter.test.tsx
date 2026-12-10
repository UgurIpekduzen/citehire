import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { FakeApi, renderWithProviders } from '../test/render'
import { Approvals } from './Approvals'

// Expectations written before the window was made: a letter longer than the
// lines the box shows is cut and opens whole in a window, which shows the
// subject, the whole text and the attachment, takes the focus, closes with
// Escape, its button or a click beside it and gives the focus back; a short
// letter has no cut and no button. jsdom lays nothing out, so the heights
// the card measures are stood in for.

async function setup() {
  const api = new FakeApi()
  await api.requestApproval({
    pseudonym: 'C-1001',
    reason: 'first interview',
    starts_at: new Date(Date.now() + 4 * 86_400_000).toISOString(),
    minutes: 45,
    location: 'Room 4',
    online: false,
    language: 'en',
  })
  renderWithProviders(<Approvals api={api} />, { api, route: '/', role: 'manager' })
  return userEvent.setup()
}

// A letter as tall as `text` pixels in a box that shows 160.
function letterHeight(text: number) {
  vi.spyOn(HTMLElement.prototype, 'scrollHeight', 'get').mockImplementation(function (this: HTMLElement) {
    return this.classList.contains('letter') ? text : 0
  })
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockImplementation(function (this: HTMLElement) {
    return this.classList.contains('letter') ? Math.min(text, 160) : 0
  })
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('the letter of an approval request', () => {
  it('opens a long letter whole in a window', async () => {
    letterHeight(600)
    const user = await setup()
    const card = await screen.findByRole('article', { name: 'C-1001' })
    const more = await within(card).findByRole('button', { name: 'Open the whole text' })
    expect(card.querySelector('.letter')).toHaveClass('clipped')
    await user.click(more)
    const window = screen.getByRole('dialog', { name: 'Invitation preview' })
    expect(within(window).getByText('Subject: Invitation to a first interview')).toBeInTheDocument()
    expect(within(window).getByText(/We would like to invite you/)).toBeInTheDocument()
    expect(within(window).getByText('invitation.ics')).toBeInTheDocument()
    expect(within(window).getByRole('button', { name: 'Close' })).toHaveFocus()
  })

  it('closes the window with Escape', async () => {
    letterHeight(600)
    const user = await setup()
    const card = await screen.findByRole('article', { name: 'C-1001' })
    const more = await within(card).findByRole('button', { name: 'Open the whole text' })
    await user.click(more)
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(more).toHaveFocus()
  })

  it('closes the window with its button or beside it', async () => {
    letterHeight(600)
    const user = await setup()
    const card = await screen.findByRole('article', { name: 'C-1001' })
    await user.click(await within(card).findByRole('button', { name: 'Open the whole text' }))
    await user.click(screen.getByRole('button', { name: 'Close' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    // A click on the letter itself opens it too.
    await user.click(card.querySelector('.letter')!)
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    await user.click(document.querySelector('.backdrop')!)
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('leaves a short letter whole with no button', async () => {
    letterHeight(120)
    await setup()
    const card = await screen.findByRole('article', { name: 'C-1001' })
    await within(card).findByText(/We would like to invite you/)
    expect(within(card).queryByRole('button', { name: 'Open the whole text' })).not.toBeInTheDocument()
    expect(card.querySelector('.letter')).not.toHaveClass('clipped')
  })
})
