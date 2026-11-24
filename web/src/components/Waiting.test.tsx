import { act, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { FakeApi, renderWithProviders } from '../test/render'
import { POLL_MS, Waiting } from './Waiting'

afterEach(() => vi.useRealTimers())

async function tick(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms)
  })
}

describe('the wait of a long model call', () => {
  it('says what is happening and shows no counter without a posting', () => {
    renderWithProviders(<Waiting message="Ranking the candidates." />, { lang: 'en' })
    expect(screen.getByRole('status')).toHaveTextContent('Ranking the candidates.')
    expect(screen.queryByText(/CVs done/)).toBeNull()
  })

  it('loops until the first CV is done, then fills in proportion', async () => {
    vi.useFakeTimers()
    const api = new FakeApi()
    api.progress = { done: 0, total: 4, best: [] }
    const { container } = renderWithProviders(<Waiting message="Ranking." postingId="P-1" />, {
      lang: 'en',
      api,
    })
    await tick(10)
    expect(screen.getByText('0/4 CVs done')).toBeInTheDocument()
    expect(container.querySelector('.waiting-bar')).not.toBeNull()
    expect(screen.queryByRole('progressbar')).toBeNull()

    api.progress = { done: 1, total: 4, best: [] }
    await tick(POLL_MS)
    expect(screen.getByText('1/4 CVs done')).toBeInTheDocument()
    expect(container.querySelector('.waiting-bar')).toBeNull()
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '25')
    expect(container.querySelector('.waiting-fill')).toHaveStyle({ width: '25%' })

    api.progress = { done: 3, total: 4, best: [] }
    await tick(POLL_MS)
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '75')
  })

  it('writes the count in Turkish', async () => {
    vi.useFakeTimers()
    const api = new FakeApi()
    api.progress = { done: 2, total: 5, best: [] }
    const { container } = renderWithProviders(<Waiting message="Sıralanıyor." postingId="P-1" />, {
      lang: 'tr',
      api,
    })
    await tick(10)
    expect(screen.getByText('2/5 CV tamamlandı')).toBeInTheDocument()
    expect(container.querySelector('.waiting-fill')).toHaveStyle({ width: '40%' })
  })

  it('lists the best so far and slides the rows when the order changes', async () => {
    vi.useFakeTimers()
    const api = new FakeApi()
    api.progress = {
      done: 2,
      total: 10,
      best: [
        { pseudonym: 'C-AAAA', score: 0.5, met: 4, total: 8 },
        { pseudonym: 'C-BBBB', score: 0.25, met: 2, total: 8 },
      ],
    }
    renderWithProviders(<Waiting message="Ranking." postingId="P-1" />, { lang: 'en', api })
    await tick(10)
    expect(screen.getByRole('region', { name: 'Best So Far' })).toBeInTheDocument()
    expect(screen.getByText('4/8 requirements')).toBeInTheDocument()
    expect(screen.getByText('50')).toBeInTheDocument()
    expect(screen.getByText(/the order can change/)).toBeInTheDocument()
    const rows = () => screen.getAllByRole('listitem')
    expect(rows().map((row) => row.textContent)).toEqual([
      expect.stringContaining('C-AAAA'),
      expect.stringContaining('C-BBBB'),
    ])
    const second = rows()[1]

    api.progress = {
      done: 3,
      total: 10,
      best: [
        { pseudonym: 'C-BBBB', score: 0.75, met: 6, total: 8 },
        { pseudonym: 'C-AAAA', score: 0.5, met: 4, total: 8 },
      ],
    }
    await tick(POLL_MS)
    // The same row element moves to the top: its position changes, it is
    // not drawn again.
    expect(rows()[0]).toBe(second)
    expect(second.style.transform).toBe('translateY(0px)')
  })

  it('shows no list while nothing is judged', async () => {
    vi.useFakeTimers()
    const api = new FakeApi()
    api.progress = { done: 0, total: 10, best: [] }
    renderWithProviders(<Waiting message="Ranking." postingId="P-1" />, { lang: 'en', api })
    await tick(10)
    expect(screen.queryByRole('region')).toBeNull()
  })
})
