import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { MeasureRun, MeasureSet } from '../api/client'
import { FakeApi, HEALTHY, renderWithProviders } from '../test/render'
import { Status } from '../pages/Status'

function run(precision: number, recall: number, when = '2026-12-07T10:00:00+00:00'): MeasureRun {
  return {
    when,
    commit: 'abc1234',
    postings: 8,
    repeat: 3,
    precision,
    recall,
    importance: 0.98,
    years: 1,
    seconds: 4,
    groups: [],
  }
}

const REAL: MeasureSet = {
  name: 'real',
  startable: true,
  runs: [run(0.68, 0.81, '2026-12-01T10:00:00+00:00'), run(0.7, 0.6)],
  moved: [{ group: 'faq', metric: 'recall', before: 0.9, after: 0.6 }],
}
const LAYOUTS: MeasureSet = { name: 'layouts', startable: true, runs: [], moved: [] }

async function show(sets: MeasureSet[], token = true) {
  const api = new FakeApi()
  api.health = HEALTHY
  api.measures.sets = sets
  renderWithProviders(<Status api={api} />, { lang: 'en', token: token ? 'key' : null })
  return { api, user: userEvent.setup() }
}

describe('the extraction quality block', () => {
  it('shows the last numbers and what moved', async () => {
    await show([REAL, LAYOUTS])
    const block = await screen.findByRole('region', { name: 'Extraction quality' })
    expect(within(block).getByText('Real postings')).toBeInTheDocument()
    expect(within(block).getByText('70.0%')).toBeInTheDocument()
    expect(within(block).getByText(/faq, recall 90.0% → 60.0%/)).toBeInTheDocument()
    expect(within(block).getByText('This set has not been measured yet.')).toBeInTheDocument()
  })

  it('starts a measure by the name of the set', async () => {
    const { api, user } = await show([REAL])
    const block = await screen.findByRole('region', { name: 'Extraction quality' })
    await user.click(within(block).getByRole('button', { name: 'Measure again' }))
    await waitFor(() => expect(api.measuresStarted).toEqual(['real']))
  })

  it('shows the progress of a running measure and locks the others', async () => {
    const api = new FakeApi()
    api.health = HEALTHY
    api.measures.sets = [REAL, LAYOUTS]
    api.measures.run = { state: 'running', set: 'real', progress: { done: 3, total: 24, left: '0:05:10', waiting: false } }
    renderWithProviders(<Status api={api} />, { lang: 'en', token: 'key' })
    expect(await screen.findByText('Measuring: 3 / 24, about 0:05:10 left')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Stop' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Start the measure' })).toBeDisabled()
  })

  it('says why a start was refused', async () => {
    const { api, user } = await show([REAL])
    api.measureRefusal = 'busy'
    const block = await screen.findByRole('region', { name: 'Extraction quality' })
    await user.click(within(block).getByRole('button', { name: 'Measure again' }))
    expect(await screen.findByText(/busy with a ranking or a CV read/)).toBeInTheDocument()
  })

  it('says nothing without the key', async () => {
    await show([REAL], false)
    await screen.findByText('Everything is running')
    expect(screen.queryByRole('region', { name: 'Extraction quality' })).not.toBeInTheDocument()
  })

  it('writes the texts in Turkish too', async () => {
    const api = new FakeApi()
    api.health = HEALTHY
    api.measures.sets = [REAL]
    renderWithProviders(<Status api={api} />, { lang: 'tr', token: 'key' })
    const block = await screen.findByRole('region', { name: 'Çıkarım kalitesi' })
    expect(within(block).getByText('Gerçek ilanlar')).toBeInTheDocument()
    expect(within(block).getByRole('button', { name: 'Yeniden ölçün' })).toBeInTheDocument()
  })

  it('stops the running measure', async () => {
    const api = new FakeApi()
    api.health = HEALTHY
    api.measures.sets = [REAL]
    api.measures.run = { state: 'running', set: 'real', progress: { done: 3, total: 24, left: '0:05:10', waiting: false } }
    renderWithProviders(<Status api={api} />, { lang: 'en', token: 'key' })
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Stop' }))
    await waitFor(() => expect(api.measureStops).toBe(1))
    expect(await screen.findByText(/measure was stopped/)).toBeInTheDocument()
  })

  it('says when the measure waits for a person', async () => {
    const api = new FakeApi()
    api.health = HEALTHY
    api.measures.sets = [REAL]
    api.measures.run = { state: 'running', set: 'real', progress: { done: 3, total: 24, left: '0:05:10', waiting: true } }
    renderWithProviders(<Status api={api} />, { lang: 'en', token: 'key' })
    expect(await screen.findByText(/waiting because a person’s request is using the model/)).toBeInTheDocument()
  })

  it('offers a stop for a run of every set', async () => {
    const api = new FakeApi()
    api.health = HEALTHY
    api.measures.sets = [REAL]
    api.measures.run = { state: 'running', set: 'all', progress: null }
    renderWithProviders(<Status api={api} />, { lang: 'en', token: 'key' })
    expect(await screen.findByText(/every set one after the other/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Stop' })).toBeInTheDocument()
  })
})
