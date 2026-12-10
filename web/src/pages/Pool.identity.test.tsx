import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { FakeApi, renderWithProviders } from '../test/render'
import { addFiles, pickFiles, sendListed } from '../test/pool'
import { Pool } from './Pool'
const picture = (text: string, name = 'cv.png') => new File([text], name, { type: 'image/png' })

function setup({ token = 'a-token' as string | null, uncertain = false } = {}) {
  const api = new FakeApi()
  api.nextIdentity = uncertain ? 'uncertain' : 'guessed'
  const user = userEvent.setup()
  renderWithProviders(<Pool api={api} />, { api, token })
  return { api, user }
}

// Type a candidate's details under the file listed at `index`.
async function details(user: ReturnType<typeof userEvent.setup>, index = 0) {
  const item = screen.getAllByRole('listitem').filter((li) => li.classList.contains('staged-item'))[index]
  await user.click(within(item).getByText("Candidate's details (optional)"))
  await user.type(within(item).getByLabelText('Full name'), 'Zerrin Koç')
  await user.type(within(item).getByLabelText('Email'), 'zerrin@example.com')
  return item
}

const add = addFiles

describe('the identity of a CV on the pool screen', () => {
  it('sends typed details with one file and then forgets them', async () => {
    const { api, user } = setup()
    await pickFiles(user, picture('Developer'))
    const item = await details(user)
    expect(within(item).getByText("Candidate's details typed")).toBeInTheDocument()
    await sendListed(user)
    await screen.findByText('1 CVs added.')
    expect(api.sentIdentities).toEqual([
      { name: 'Zerrin Koç', email: 'zerrin@example.com', phone: '' },
    ])
    expect(screen.queryByLabelText('Full name')).not.toBeInTheDocument()
    expect(screen.getByText('Confirmed')).toBeInTheDocument()
    expect(document.body.textContent).not.toContain('Zerrin')
  })

  it('sends nothing when no detail is typed', async () => {
    const { api, user } = setup()
    await add(user, picture('Developer'))
    await screen.findByText('1 CVs added.')
    expect(api.sentIdentities).toEqual([undefined])
  })

  it('sends the details typed for a file with that file only', async () => {
    const { api, user } = setup()
    await pickFiles(user, [picture('One', 'a.png'), picture('Two', 'b.png'), picture('Three', 'c.png')])
    await details(user, 1)
    await sendListed(user)
    await screen.findByText('3 CVs added.')
    expect(api.fileUploads).toEqual(['a.png', 'b.png', 'c.png'])
    expect(api.sentIdentities).toEqual([
      undefined,
      { name: 'Zerrin Koç', email: 'zerrin@example.com', phone: '' },
      undefined,
    ])
  })

  it('lists the files and sends nothing until asked', async () => {
    const { api, user } = setup()
    await pickFiles(user, [picture('One', 'a.png'), picture('Two', 'b.png')])
    expect(screen.getByRole('heading', { name: '2 files chosen' })).toBeInTheDocument()
    expect(api.fileUploads).toEqual([])
    await user.click(screen.getByRole('button', { name: 'Take a.png off the list' }))
    expect(screen.getByRole('button', { name: 'Add 1 CVs' })).toBeInTheDocument()
    await sendListed(user)
    await screen.findByText('1 CVs added.')
    expect(api.fileUploads).toEqual(['b.png'])
  })

  it('forgets the files listed when cancelled', async () => {
    const { api, user } = setup()
    await pickFiles(user, picture('One', 'a.png'))
    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('button', { name: /^Add \d+ CVs$/ })).not.toBeInTheDocument()
    expect(api.fileUploads).toEqual([])
  })

  it('marks an uncertain CV and counts it as not ranked', async () => {
    const { user } = setup({ uncertain: true })
    await add(user, picture('Developer'))
    const chip = await screen.findByText('Uncertain')
    expect(chip.dataset.tip).toMatch(/^No name could be taken from the CV/)
    expect(chip).toHaveAttribute('tabindex', '0')
    expect(screen.getByText(/1 CVs wait for their identity/)).toBeInTheDocument()
  })

  it('confirms an uncertain CV with the typed identity', async () => {
    const { api, user } = setup({ uncertain: true })
    await add(user, picture('Developer'))
    await user.click(
      await screen.findByRole('button', { name: 'Confirm the identity of candidate C-1000' }),
    )
    const form = screen.getByRole('form', { name: 'Confirm identity C-1000' })
    expect(screen.getByRole('dialog', { name: 'Confirm identity C-1000' })).toContainElement(form)
    expect(within(form).getByLabelText('Full name')).toHaveFocus()
    await user.type(within(form).getByLabelText('Full name'), 'Zerrin Koç')
    await user.click(within(form).getByRole('button', { name: 'Confirm' }))
    expect(await screen.findByText('Confirmed')).toBeInTheDocument()
    expect(api.confirmations).toEqual([
      { pseudonym: 'C-1000', identity: { name: 'Zerrin Koç', email: '', phone: '' } },
    ])
    expect(screen.queryByText('Uncertain')).not.toBeInTheDocument()
    expect(document.body.textContent).not.toContain('Zerrin')
  })

  it('asks for the key before it confirms', async () => {
    const { user } = setup({ uncertain: true, token: null })
    await add(user, picture('Developer'))
    await user.click(
      await screen.findByRole('button', { name: 'Confirm the identity of candidate C-1000' }),
    )
    expect(screen.queryByRole('form', { name: 'Confirm identity C-1000' })).not.toBeInTheDocument()
    expect(screen.getByText('Not signed in on this browser')).toBeInTheDocument()
  })
})

describe('the country code of a phone', () => {
  it('goes with the number, Turkey by default', async () => {
    const { api, user } = setup()
    await pickFiles(user, picture('Developer'))
    await details(user)
    expect(screen.getByLabelText('Country code')).toHaveValue('TR')
    await user.type(screen.getByLabelText('Phone'), '0532 201 45 67')
    await sendListed(user)
    await screen.findByText('1 CVs added.')
    expect(api.sentIdentities[0]?.phone).toBe('+90 532 201 45 67')
  })

  it('can be changed before or after the number', async () => {
    const { api, user } = setup()
    await pickFiles(user, picture('Developer'))
    await details(user)
    await user.type(screen.getByLabelText('Phone'), '170 1234567')
    await user.selectOptions(screen.getByLabelText('Country code'), 'DE')
    await sendListed(user)
    await screen.findByText('1 CVs added.')
    expect(api.sentIdentities[0]?.phone).toBe('+49 170 1234567')
    expect(screen.queryByLabelText('Phone')).not.toBeInTheDocument()
  })
})
