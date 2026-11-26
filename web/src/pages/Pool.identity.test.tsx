import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { FakeApi, renderWithProviders } from '../test/render'
import { Pool } from './Pool'

const FILES = 'Choose files (.pdf, .png, .jpg)'
const picture = (text: string, name = 'cv.png') => new File([text], name, { type: 'image/png' })

function setup({ token = 'a-token' as string | null, uncertain = false } = {}) {
  const api = new FakeApi()
  api.nextIdentity = uncertain ? 'uncertain' : 'guessed'
  const user = userEvent.setup()
  renderWithProviders(<Pool api={api} />, { token })
  return { api, user }
}

async function details(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByText("Candidate's details (optional)"))
  await user.type(screen.getByLabelText('Full name'), 'Zerrin Koç')
  await user.type(screen.getByLabelText('Email'), 'zerrin@example.com')
}

const add = (user: ReturnType<typeof userEvent.setup>, files: File | File[]) =>
  user.upload(screen.getByLabelText(FILES), files)

describe('the identity of a CV on the pool screen', () => {
  it('sends typed details with one file and then forgets them', async () => {
    const { api, user } = setup()
    await details(user)
    await add(user, picture('Developer'))
    await screen.findByText('1 CVs added.')
    expect(api.sentIdentities).toEqual([
      { name: 'Zerrin Koç', email: 'zerrin@example.com', phone: '' },
    ])
    expect(screen.getByLabelText('Full name')).toHaveValue('')
    expect(screen.getByText('Confirmed')).toBeInTheDocument()
  })

  it('sends nothing when no detail is typed', async () => {
    const { api, user } = setup()
    await add(user, picture('Developer'))
    await screen.findByText('1 CVs added.')
    expect(api.sentIdentities).toEqual([undefined])
  })

  it('adds no file when details are typed for several', async () => {
    const { api, user } = setup()
    await details(user)
    await add(user, [picture('One', 'a.png'), picture('Two', 'b.png')])
    expect(await screen.findByText(/details belong to one CV/)).toBeInTheDocument()
    expect(api.fileUploads).toEqual([])
  })

  it('marks an uncertain CV and counts it as not ranked', async () => {
    const { user } = setup({ uncertain: true })
    await add(user, picture('Developer'))
    expect(await screen.findByText('Uncertain')).toBeInTheDocument()
    expect(screen.getByText(/1 CVs wait for their identity/)).toBeInTheDocument()
  })

  it('confirms an uncertain CV with the typed identity', async () => {
    const { api, user } = setup({ uncertain: true })
    await add(user, picture('Developer'))
    await user.click(
      await screen.findByRole('button', { name: 'Confirm the identity of candidate C-1000' }),
    )
    const form = screen.getByRole('form', { name: 'Confirm identity C-1000' })
    // The form opens above the table: focus brings it into view.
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
    expect(screen.getByLabelText('API key')).toBeInTheDocument()
  })
})

describe('the country code of a phone', () => {
  it('goes with the number, Turkey by default', async () => {
    const { api, user } = setup()
    await details(user)
    expect(screen.getByLabelText('Country code')).toHaveValue('TR')
    await user.type(screen.getByLabelText('Phone'), '0532 201 45 67')
    await add(user, picture('Developer'))
    await screen.findByText('1 CVs added.')
    expect(api.sentIdentities[0]?.phone).toBe('+90 532 201 45 67')
  })

  it('can be changed before or after the number', async () => {
    const { api, user } = setup()
    await details(user)
    await user.type(screen.getByLabelText('Phone'), '170 1234567')
    await user.selectOptions(screen.getByLabelText('Country code'), 'DE')
    await add(user, picture('Developer'))
    await screen.findByText('1 CVs added.')
    expect(api.sentIdentities[0]?.phone).toBe('+49 170 1234567')
    expect(screen.getByLabelText('Phone')).toHaveValue('')
  })
})
