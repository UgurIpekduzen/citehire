import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import App from '../App'
import { FakeApi, renderWithProviders } from '../test/render'

// Expectations written before the screen: a tab with no role shows the two
// roles with what each can do and nothing else of the application; picking
// one opens the page of the address; the top bar leads back to the choice.

function show(role: 'recruiter' | 'manager' | null) {
  const api = new FakeApi()
  renderWithProviders(<App />, { api, role, route: '/pool', lang: 'en' })
  return userEvent.setup()
}

beforeEach(() => window.sessionStorage.clear())

describe('the choice of a role', () => {
  it('lists what each role can do and hides the screens', () => {
    show(null)
    const recruiter = screen.getByRole('region', { name: 'Recruiter' })
    expect(within(recruiter).getAllByRole('listitem')).toHaveLength(5)
    expect(within(recruiter).getByText('Erases a candidate for good.')).toBeInTheDocument()
    const manager = screen.getByRole('region', { name: 'Hiring Manager' })
    expect(within(manager).getAllByRole('listitem')).toHaveLength(4)
    expect(within(manager).getByText('Approves or rejects requests.')).toBeInTheDocument()
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
  })

  it('opens the page of the address in the role picked', async () => {
    const user = show(null)
    await user.click(screen.getByRole('button', { name: 'Continue as recruiter' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'CV Pool' })).toBeInTheDocument()
    expect(window.sessionStorage.getItem('citehire.role')).toBe('recruiter')
  })

  it('goes back to the choice from the top bar', async () => {
    const user = show('manager')
    await user.click(screen.getByRole('button', { name: /Change the role/ }))
    expect(screen.getByRole('heading', { name: 'Which role do you work in?' })).toBeInTheDocument()
    expect(window.sessionStorage.getItem('citehire.role')).toBeNull()
  })
})
