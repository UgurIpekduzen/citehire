import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { FakeApi, renderWithProviders } from '../test/render'
import { TeamPanel } from './TeamPanel'

function show(prepare?: (api: FakeApi) => void, options: { as?: string; token?: string | null } = {}) {
  if (options.as) window.sessionStorage.setItem('citehire.approver', options.as)
  const api = new FakeApi()
  prepare?.(api)
  renderWithProviders(<TeamPanel api={api} />, { api, token: options.token })
  return { api, user: userEvent.setup() }
}

describe('the team on the System page', () => {
  it('lists the people with their roles and marks the one picked', async () => {
    show(undefined, { as: 'Mert' })
    const list = await screen.findByRole('list')
    expect(within(list).getByText('Ayşe')).toBeInTheDocument()
    expect(within(list).getByText('Recruiter')).toBeInTheDocument()
    expect(within(list).getByText('(you)')).toBeInTheDocument()
    expect(within(list).getByText('Mert').closest('li')).toHaveTextContent('(you)')
  })

  it('adds a person and lists them', async () => {
    const { api, user } = show()
    const add = await screen.findByRole('form', { name: 'Add a person to the team' })
    await user.type(within(add).getByLabelText('Name'), 'Selin')
    await user.type(within(add).getByLabelText('Role'), 'Technical reviewer')
    await user.click(within(add).getByRole('button', { name: 'Add' }))
    expect(await screen.findByText('Selin added.')).toBeInTheDocument()
    expect(api.team.map((m) => m.name)).toEqual(['Ayşe', 'Mert', 'Selin'])
    expect(within(screen.getByRole('list')).getByText('Selin')).toBeInTheDocument()
  })

  it('shows why a full name is refused', async () => {
    const { api, user } = show()
    const add = await screen.findByRole('form', { name: 'Add a person to the team' })
    await user.type(within(add).getByLabelText('Name'), 'Selin Kaya')
    await user.type(within(add).getByLabelText('Role'), 'Recruiter')
    await user.click(within(add).getByRole('button', { name: 'Add' }))
    expect(await screen.findByText(/The action failed/)).toBeInTheDocument()
    expect(api.team).toHaveLength(2)
  })

  it('changes the role of a person', async () => {
    const { api, user } = show()
    await user.click(await screen.findByRole('button', { name: 'Edit Ayşe' }))
    const role = screen.getAllByLabelText('Role')[0]
    await user.clear(role)
    await user.type(role, 'Hiring manager')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Ayşe saved.')).toBeInTheDocument()
    expect(api.team[0]).toEqual({ id: 1, name: 'Ayşe', role: 'Hiring manager' })
  })

  it('takes a person off the list and says the records stay', async () => {
    const { api, user } = show()
    await user.click(await screen.findByRole('button', { name: 'Remove Mert from the list' }))
    const asked = screen.getByRole('dialog', { name: /Take Mert off the list/ })
    expect(api.team).toHaveLength(2)
    expect(within(asked).getByRole('button', { name: 'Cancel' })).toHaveFocus()
    await user.click(within(asked).getByRole('button', { name: 'Remove' }))
    expect(
      await screen.findByText('Mert removed from the list. Their past records are unchanged.'),
    ).toBeInTheDocument()
    expect(api.team.map((m) => m.name)).toEqual(['Ayşe'])
  })

  it('keeps a person when the removal is not confirmed', async () => {
    const { api, user } = show()
    await user.click(await screen.findByRole('button', { name: 'Remove Mert from the list' }))
    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Remove Mert from the list' }))
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(api.team).toHaveLength(2)
  })

  it('says the list is empty', async () => {
    show((a) => {
      a.team = []
    })
    expect(
      await screen.findByText(
        'The team list is empty: add people before approving, answering about years or erasing.',
      ),
    ).toBeInTheDocument()
  })

  it('asks to sign in and lists nothing without it', async () => {
    show(undefined, { token: null })
    expect(screen.getByText('Not signed in on this browser')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('list')).not.toBeInTheDocument())
  })
})
