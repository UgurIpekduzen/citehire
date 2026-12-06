import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { Tooltips } from './Tooltips'

// The themed tip: shown for a mouse that rests and for a keyboard focus,
// tied to its element while it shows, gone on Escape or a press.
describe('the themed tip', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  function page() {
    render(
      <>
        <button type="button" data-tip="Remove the CV">
          x
        </button>
        <Tooltips />
      </>,
    )
    return screen.getByRole('button')
  }

  it('shows the tip after a mouse rests on the element', () => {
    const button = page()
    fireEvent.pointerOver(button, { pointerType: 'mouse' })
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument()
    act(() => vi.advanceTimersByTime(400))
    const tip = screen.getByRole('tooltip')
    expect(tip).toHaveTextContent('Remove the CV')
    expect(button).toHaveAttribute('aria-describedby', tip.id)
  })

  it('does not show for a touch', () => {
    const button = page()
    fireEvent.pointerOver(button, { pointerType: 'touch' })
    act(() => vi.advanceTimersByTime(400))
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument()
  })

  it('shows the tip for a focus that Tab gave, not for another', () => {
    const button = page()
    act(() => button.focus())
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument()
    act(() => button.blur())
    fireEvent.keyDown(document, { key: 'Tab' })
    act(() => button.focus())
    expect(screen.getByRole('tooltip')).toHaveTextContent('Remove the CV')
  })

  it('hides on Escape and frees the element', () => {
    const button = page()
    fireEvent.pointerOver(button, { pointerType: 'mouse' })
    act(() => vi.advanceTimersByTime(400))
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument()
    expect(button).not.toHaveAttribute('aria-describedby')
  })
})
