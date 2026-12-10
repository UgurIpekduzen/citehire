import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { FakeApi, renderWithProviders } from '../test/render'
import { ReadingSignals } from './ReadingSignals'

const LOCAL = {
  read_by: 'local' as const,
  postings: 4,
  items: 50,
  dropped: 6,
  excluded: 1,
  long_names: 5,
  preferred: 8,
  groups: 2,
  empty: 0,
  no_preferred: 1,
  reviewed: 2,
  untouched: 1,
  removed: 3,
  added: 1,
  importance_changed: 0,
  years_changed: 0,
  ungrouped: 0,
}

describe('ReadingSignals', () => {
  it('says when nothing was read yet', async () => {
    renderWithProviders(<ReadingSignals api={new FakeApi()} />)
    expect(await screen.findByText(/No posting has been read/)).toBeInTheDocument()
  })

  it('shows the counts of each reader', async () => {
    const api = new FakeApi()
    api.signals = { postings: 4, readers: [LOCAL], skipped: { identity: 2 } }
    renderWithProviders(<ReadingSignals api={api} />)
    expect(await screen.findByRole('row', { name: /Requirements a posting 12.5/ })).toBeInTheDocument()
    expect(screen.getByRole('row', { name: /Approved as read 1 of 2/ })).toBeInTheDocument()
    expect(screen.getByRole('row', { name: /Removed per list 1.5/ })).toBeInTheDocument()
    expect(screen.getByText(/a name or a contact detail in the posting: 2/)).toBeInTheDocument()
  })
})
