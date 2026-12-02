import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router'
import { describe, expect, it } from 'vitest'
import type { RankedCandidate } from '../api/client'
import { FakeApi, renderWithProviders } from '../test/render'
import { Candidate } from './Candidate'
import { Pool } from './Pool'

const RANKED: RankedCandidate = {
  rank: 1,
  pseudonym: 'C-1000',
  score: 0.5,
  coverage: 0.5,
  similarity: 0.5,
  applied: true,
  judgements: [{ skill: 'Python', importance: 'required', status: 'met', quote: 'Python developer', note: '' }],
}

async function setup(waits: boolean, lang: 'tr' | 'en' = 'en') {
  const api = new FakeApi()
  api.ranking = [RANKED]
  await api.uploadPosting('text')
  await api.uploadCv('Ada Example\nPython developer, 4 years.')
  if (waits) api.pending.set('C-1000', '[NAME]\nSales manager, 6 years.')
  renderWithProviders(
    <Routes>
      <Route path="/candidate/:pseudonym" element={<Candidate api={api} />} />
    </Routes>,
    { lang, route: '/candidate/C-1000', posting: 'P-1', token: 'a-token' },
  )
  return { api, user: userEvent.setup() }
}

describe('a newer CV that waits for a person', () => {
  it('is said on the card with a chip', async () => {
    await setup(true)
    expect(await screen.findByText('New CV waiting')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'A new CV came from this candidate' })).toBeInTheDocument()
  })

  it('is not said when nothing waits', async () => {
    await setup(false)
    await screen.findByRole('heading', { level: 1, name: 'C-1000' })
    expect(screen.queryByText('New CV waiting')).not.toBeInTheDocument()
  })

  it('shows the two texts side by side', async () => {
    const { user } = await setup(true)
    await user.click(await screen.findByRole('button', { name: 'Compare the two CVs' }))
    expect(await screen.findByText('Kept CV (evaluated now)')).toBeInTheDocument()
    expect(screen.getByText(/Sales manager, 6 years/)).toBeInTheDocument()
  })

  it('takes the newer CV and then says nothing waits', async () => {
    const { api, user } = await setup(true)
    await user.click(await screen.findByRole('button', { name: 'Compare the two CVs' }))
    await user.click(await screen.findByRole('button', { name: 'Take the new CV' }))
    expect(api.pendingDecisions).toEqual([['C-1000', true]])
    await waitFor(() => expect(screen.queryByText('New CV waiting')).not.toBeInTheDocument())
  })

  it('turns the newer CV down', async () => {
    const { api, user } = await setup(true)
    await user.click(await screen.findByRole('button', { name: 'Compare the two CVs' }))
    await user.click(await screen.findByRole('button', { name: 'Turn down' }))
    expect(api.pendingDecisions).toEqual([['C-1000', false]])
  })

  it('says the refusal of the API', async () => {
    const { api, user } = await setup(true)
    api.unauthorized = true
    await user.click(await screen.findByRole('button', { name: 'Compare the two CVs' }))
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })

  it('is said in Turkish', async () => {
    await setup(true, 'tr')
    expect(await screen.findByText('Yeni CV bekliyor')).toBeInTheDocument()
  })
})

describe('the pool with a newer CV waiting', () => {
  it('marks the person', async () => {
    const api = new FakeApi()
    await api.uploadCv('Ada Example\nPython developer, 4 years.')
    api.pending.set('C-1000', 'Sales manager.')
    renderWithProviders(<Pool api={api} />, { token: 'a-token' })
    expect(await screen.findByText('New CV waiting')).toBeInTheDocument()
  })
})
