import { act, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { renderWithProviders } from '../test/render'
import { Waiting } from './Waiting'

afterEach(() => vi.useRealTimers())

describe('the wait of a long model call', () => {
  it('says what is happening and counts the seconds that really passed', () => {
    vi.useFakeTimers()
    renderWithProviders(<Waiting message="Ranking the candidates." />, { lang: 'en' })
    expect(screen.getByRole('status')).toHaveTextContent('Ranking the candidates.')
    expect(screen.getByText('0 s')).toBeInTheDocument()
    act(() => {
      vi.advanceTimersByTime(7000)
    })
    expect(screen.getByText('7 s')).toBeInTheDocument()
  })

  it('counts in the language of the screen', () => {
    renderWithProviders(<Waiting message="Aday değerlendiriliyor." />, { lang: 'tr' })
    expect(screen.getByText('0 sn')).toBeInTheDocument()
  })
})
