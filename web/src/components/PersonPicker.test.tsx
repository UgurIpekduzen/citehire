import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { FakeApi, renderWithProviders } from '../test/render'
import { PersonPicker } from './PersonPicker'

function show(prepare?: (api: FakeApi) => void, token: string | null = 'a-token') {
  const api = new FakeApi()
  prepare?.(api)
  renderWithProviders(<PersonPicker />, { api, token })
  return { api, user: userEvent.setup() }
}

describe('the person in the top bar', () => {
  it('lists the team and keeps the one picked for the tab', async () => {
    const { user } = show()
    const picker = await screen.findByRole('combobox', { name: 'Working as' })
    expect(picker).toHaveValue('')
    await user.selectOptions(picker, 'Mert · Hiring manager')
    expect(picker).toHaveValue('2')
    expect(window.sessionStorage.getItem('citehire.approver')).toBe('Mert')
  })

  it('picks the person kept for the tab again', async () => {
    window.sessionStorage.setItem('citehire.approver', 'ayşe')
    show()
    expect(await screen.findByRole('combobox', { name: 'Working as' })).toHaveValue('1')
  })

  it('leads to the System page when the team is empty', async () => {
    show((a) => {
      a.team = []
    })
    expect(await screen.findByRole('link', { name: 'Add the team' })).toHaveAttribute('href', '/status#team')
  })

  it('shows nothing without the API key', () => {
    show(undefined, null)
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
  })
})
