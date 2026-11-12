import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { MAX_TEXT_CHARS } from '../api/client'
import { FakeApi, renderWithProviders } from '../test/render'
import { Pool } from './Pool'

const CV = `Ayşe Örnek
ayse.ornek@example.com | +90 532 000 00 01

Backend developer, 5 years. Python and PostgreSQL.`

function setup() {
  const api = new FakeApi()
  const user = userEvent.setup()
  renderWithProviders(<Pool api={api} />)
  return { api, user }
}

async function addCv(user: ReturnType<typeof userEvent.setup>, text = CV) {
  await user.click(screen.getByLabelText('CV text'))
  await user.paste(text)
  await user.click(screen.getByRole('button', { name: 'Add to the pool' }))
}

describe('the CV pool screen', () => {
  it('starts with an empty pool and says so', async () => {
    setup()
    expect(await screen.findByText(/The pool is empty/)).toBeInTheDocument()
  })

  it('shows an added CV by its pseudonym', async () => {
    const { user } = setup()
    await addCv(user)
    expect(await screen.findByText('1 CVs added.')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Show candidate C-1000' }),
    ).toBeInTheDocument()
  })

  it('shows no identity on the screen once the CV is in', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    await waitFor(() => expect(screen.getByText(/\[NAME\]/)).toBeInTheDocument())
    const page = document.body.textContent ?? ''
    for (const value of ['Ayşe', 'Örnek', 'ayse.ornek@example.com', '532 000 00 01']) {
      expect(page).not.toContain(value)
    }
    // What was pasted is gone from the box as well.
    expect(screen.getByLabelText('CV text')).toHaveValue('')
  })

  it('shows what the agent sees when a candidate is chosen', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    const content = await screen.findByText(/Backend developer, 5 years/)
    expect(content).toHaveAttribute('translate', 'no')
  })

  it('keeps the identity fields locked', async () => {
    setup()
    expect(await screen.findByText('Locked · the agent cannot access')).toBeInTheDocument()
    expect(screen.getAllByText('••••••••')).toHaveLength(3)
  })

  it('loads the sample pool of five made-up CVs', async () => {
    const { api, user } = setup()
    await user.click(screen.getByRole('button', { name: 'Load the sample pool' }))
    expect(await screen.findByText('5 CVs added.')).toBeInTheDocument()
    expect(api.uploads).toHaveLength(5)
    expect(screen.getAllByRole('button', { name: /Show candidate C-/ })).toHaveLength(5)
  })

  it('does not add the sample pool twice', async () => {
    const { user } = setup()
    const load = screen.getByRole('button', { name: 'Load the sample pool' })
    await user.click(load)
    await screen.findByText('5 CVs added.')
    await user.click(load)
    expect(
      await screen.findByText('5 CVs were already in the pool and were not added again.'),
    ).toBeInTheDocument()
    expect(screen.queryByText(/CVs added/)).not.toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /Show candidate C-/ })).toHaveLength(5)
  })

  it('tells new, updated and known CVs apart in one report', async () => {
    const { user } = setup()
    await addCv(user, 'Ada Test\nPython developer.')
    await screen.findByText('1 CVs added.')
    const file = (text: string) => new File([text], 'cv.txt', { type: 'text/plain' })
    await user.upload(screen.getByLabelText('Choose files (.txt)'), [
      file('Ada Test\nPython and SQL developer.'),
      file('Ada Test\nPython and SQL developer.'),
      file('Bo New\nAnalyst.'),
    ])
    expect(
      await screen.findByText(
        '1 CVs added. 1 CVs updated. 1 CVs were already in the pool and were not added again.',
      ),
    ).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /Show candidate C-/ })).toHaveLength(2)
  })

  it('asks for a text before sending anything', async () => {
    const { api, user } = setup()
    await user.click(screen.getByRole('button', { name: 'Add to the pool' }))
    expect(await screen.findByText('Write a CV text or choose a file first.')).toBeInTheDocument()
    expect(api.uploads).toHaveLength(0)
  })

  it('refuses a text the API would refuse', async () => {
    const { api, user } = setup()
    await addCv(user, 'x'.repeat(MAX_TEXT_CHARS + 1))
    expect(await screen.findByText(/at most 20,000 characters/)).toBeInTheDocument()
    expect(api.uploads).toHaveLength(0)
  })

  it('reports what went in when some CVs fail', async () => {
    const { api, user } = setup()
    api.failFrom = 3
    await user.click(screen.getByRole('button', { name: 'Load the sample pool' }))
    expect(await screen.findByText('2 CVs added, 3 could not be added.')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /Show candidate C-/ })).toHaveLength(2)
  })

  it('says so when the API cannot be reached', async () => {
    const api = new FakeApi()
    api.unreachable = true
    renderWithProviders(<Pool api={api} />)
    expect(await screen.findByText(/The API cannot be reached/)).toBeInTheDocument()
  })

  it('marks the chosen candidate for assistive technology', async () => {
    const { user } = setup()
    await addCv(user)
    await screen.findByText('1 CVs added.')
    const button = screen.getByRole('button', { name: 'Show candidate C-1000' })
    expect(button).toHaveAttribute('aria-current', 'true')
  })
})
