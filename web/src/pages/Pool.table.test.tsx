import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { CvCreated, IdentityStatus } from '../api/client'
import { FakeApi, renderWithProviders } from '../test/render'
import { openPanel, pickFiles, sendListed } from '../test/pool'
import { Pool } from './Pool'

// Expectations written before the page was changed: the table sorts by a
// click on four headers (added, size, source, identity) and never by the
// code; the search keeps the rows whose code holds the text; an erasure
// asks first, names the person of the top bar, and takes the row away; the
// side panel stays open while files are read.

// Three CVs: sizes 30, 10 and 20, added on the 10th, 30th and 20th.
async function pool({ who = null as string | null, token = 'a-token' as string | null } = {}) {
  const api = new FakeApi()
  const statuses: IdentityStatus[] = ['confirmed', 'uncertain', 'guessed']
  for (const [index, text] of ['Ada\n' + 'x'.repeat(25), 'Bo\nxxxxx', 'Cy\n' + 'x'.repeat(16)].entries()) {
    const made = await api.uploadCv(text)
    api.statuses.set(made.pseudonym, statuses[index])
    const day = [10, 30, 20][index]
    api.origins.set(made.pseudonym, [
      { source: 'recruiter', posting_id: '', added_at: `2026-11-${day}T09:00:00+00:00`, consent: '' },
    ])
  }
  if (who !== null) window.sessionStorage.setItem('citehire.approver', who)
  const user = userEvent.setup()
  renderWithProviders(<Pool api={api} />, { api, token })
  await screen.findByText('C-1000')
  return { api, user }
}

const order = () =>
  within(screen.getByRole('table'))
    .getAllByRole('row')
    .slice(1)
    .map((row) => within(row).getAllByRole('cell')[0].textContent)

const header = (name: RegExp) => screen.getByRole('columnheader', { name })

describe('the order of the pool table', () => {
  it('shows the newest first, marked on the added column', async () => {
    await pool()
    expect(order()).toEqual(['C-1001', 'C-1002', 'C-1000'])
    expect(header(/Added/)).toHaveAttribute('aria-sort', 'descending')
    expect(header(/Size/)).not.toHaveAttribute('aria-sort')
  })

  it('sorts by size up, down and back to the default', async () => {
    const { user } = await pool()
    const size = within(header(/Size/)).getByRole('button')
    await user.click(size)
    expect(order()).toEqual(['C-1001', 'C-1002', 'C-1000'])
    expect(header(/Size/)).toHaveAttribute('aria-sort', 'ascending')
    await user.click(size)
    expect(order()).toEqual(['C-1000', 'C-1002', 'C-1001'])
    expect(header(/Size/)).toHaveAttribute('aria-sort', 'descending')
    await user.click(size)
    expect(header(/Size/)).not.toHaveAttribute('aria-sort')
    expect(header(/Added/)).toHaveAttribute('aria-sort', 'descending')
  })

  it('brings the CVs that wait for a person first on identity', async () => {
    const { user } = await pool()
    await user.click(within(header(/Identity/)).getByRole('button'))
    expect(order()).toEqual(['C-1001', 'C-1002', 'C-1000'])
  })

  it('shows the oldest first on a click on added', async () => {
    const { user } = await pool()
    await user.click(within(header(/Added/)).getByRole('button'))
    expect(order()).toEqual(['C-1000', 'C-1002', 'C-1001'])
    expect(header(/Added/)).toHaveAttribute('aria-sort', 'ascending')
  })

  it('offers no sort on the candidate code', async () => {
    await pool()
    expect(within(header(/Candidate/)).queryByRole('button')).not.toBeInTheDocument()
  })

  it('shows a dash for a CV with no time of adding', async () => {
    const api = new FakeApi()
    const made = await api.uploadCv('Ada\nPython.')
    api.origins.set(made.pseudonym, [])
    renderWithProviders(<Pool api={api} />, { api })
    expect(await screen.findByLabelText(/before the time of adding was kept/)).toHaveTextContent('—')
  })
})

describe('the search of the pool', () => {
  it('keeps the rows whose code holds the text and counts them', async () => {
    const { user } = await pool()
    expect(screen.getByText('3 candidates')).toBeInTheDocument()
    await user.type(screen.getByRole('searchbox', { name: 'Search the candidate codes' }), '1002')
    expect(order()).toEqual(['C-1002'])
    expect(screen.getByText('Showing 1 of 3 candidates')).toBeInTheDocument()
  })

  it('says so when nothing matches', async () => {
    const { user } = await pool()
    await user.type(screen.getByRole('searchbox'), 'zz')
    expect(screen.getByText('No candidate matches the search.')).toBeInTheDocument()
  })
})

describe('erasing a candidate', () => {
  const eraseButton = (code: string) => screen.getByRole('button', { name: `Erase candidate ${code}` })

  it('asks first and erases in the name of the person picked', async () => {
    const { api, user } = await pool({ who: 'Ayşe' })
    await user.click(eraseButton('C-1001'))
    const dialog = screen.getByRole('dialog', { name: 'Erase C-1001?' })
    expect(within(dialog).getByText(/erased for good/)).toBeInTheDocument()
    expect(within(dialog).getByText('You erase as Ayşe (Recruiter).')).toBeInTheDocument()
    expect(api.erasures).toEqual([])
    await user.click(within(dialog).getByRole('button', { name: 'Erase for good' }))
    expect(await screen.findByText('C-1001 is erased.')).toBeInTheDocument()
    expect(api.erasures).toEqual([['C-1001', 'Ayşe']])
    expect(order()).toEqual(['C-1002', 'C-1000'])
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('erases nothing when cancelled or on Escape', async () => {
    const { api, user } = await pool({ who: 'Ayşe' })
    await user.click(eraseButton('C-1001'))
    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await user.click(eraseButton('C-1001'))
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(api.erasures).toEqual([])
    expect(order()).toHaveLength(3)
  })

  it('cannot erase until a person is picked in the top bar', async () => {
    const { api, user } = await pool()
    await user.click(eraseButton('C-1001'))
    const dialog = screen.getByRole('dialog', { name: 'Erase C-1001?' })
    expect(within(dialog).getByText(/Pick who you are in the top bar/)).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Erase for good' })).toBeDisabled()
    expect(api.erasures).toEqual([])
  })

  it('says why when the server refuses and keeps the row', async () => {
    const { api, user } = await pool({ who: 'Ayşe' })
    api.team = [{ id: 9, name: 'Mert', role: 'Hiring manager' }]
    await user.click(eraseButton('C-1001'))
    // The list read when the page opened still holds Ayşe; the server no
    // longer does.
    const dialog = screen.getByRole('dialog', { name: 'Erase C-1001?' })
    await user.click(within(dialog).getByRole('button', { name: 'Erase for good' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/not on the team list/)
    expect(order()).toHaveLength(3)
  })
})

describe('confirming an identity', () => {
  it('is offered on a guessed CV too, not on a confirmed one', async () => {
    await pool()
    for (const code of ['C-1001', 'C-1002']) {
      expect(
        screen.getByRole('button', { name: `Confirm the identity of candidate ${code}` }),
      ).toBeInTheDocument()
    }
    expect(
      screen.queryByRole('button', { name: 'Confirm the identity of candidate C-1000' }),
    ).not.toBeInTheDocument()
  })

  it('stays open with what was typed when the server refuses', async () => {
    const { api, user } = await pool()
    api.confirmIdentity = async () => {
      throw new Error('a typed value was left in the text')
    }
    await user.click(screen.getByRole('button', { name: 'Confirm the identity of candidate C-1002' }))
    const dialog = screen.getByRole('dialog', { name: 'Confirm identity C-1002' })
    await user.type(within(dialog).getByLabelText('Full name'), 'Zerrin')
    await user.click(within(dialog).getByRole('button', { name: 'Confirm' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/typed value was left/)
    expect(within(dialog).getByLabelText('Full name')).toHaveValue('Zerrin')
  })
})

describe('the side panel that adds CVs', () => {
  it('closes with its button and on Escape', async () => {
    const { user } = await pool()
    await openPanel(user)
    await user.click(screen.getByRole('button', { name: 'Close' }))
    expect(screen.queryByRole('dialog', { name: 'Add CVs' })).not.toBeInTheDocument()
    await openPanel(user)
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog', { name: 'Add CVs' })).not.toBeInTheDocument()
  })

  it('stays open while a file is being read', async () => {
    const { api, user } = await pool()
    let finish: (value: CvCreated) => void = () => undefined
    api.uploadCvFile = () =>
      new Promise<CvCreated>((resolve) => {
        finish = resolve
      })
    await pickFiles(user, new File(['x'], 'slow.pdf', { type: 'application/pdf' }))
    await sendListed(user)
    const panel = screen.getByRole('dialog', { name: 'Add CVs' })
    expect(within(panel).getByRole('button', { name: 'Close' })).toBeDisabled()
    await user.keyboard('{Escape}')
    await user.click(screen.getByTestId('backdrop'))
    expect(screen.getByRole('dialog', { name: 'Add CVs' })).toBeInTheDocument()
    finish({
      pseudonym: 'C-2000',
      status: 'added',
      identity: 'guessed',
      pages: 1,
      partly_read: false,
      dates_apart: false,
    } as CvCreated)
    await waitFor(() =>
      expect(screen.queryByRole('dialog', { name: 'Add CVs' })).not.toBeInTheDocument(),
    )
  })
})
