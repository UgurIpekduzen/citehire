import { act, fireEvent, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { renderWithProviders } from '../test/render'
import { FormChecks } from './FormChecks'

// The themed message of a refused form: in the screen's language, under the
// first wrong field, which takes the focus, and gone once the field changes.
describe('the form check message', () => {
  function page() {
    renderWithProviders(
      <>
        <form onSubmit={(event) => event.preventDefault()}>
          <input aria-label="Name" required />
          <input aria-label="Minutes" type="number" min={15} defaultValue={5} />
          <input aria-label="Country" pattern="[A-Z]{2}" data-check="Two letters" defaultValue="Turkey" />
          <button type="submit">Send</button>
        </form>
        <FormChecks />
      </>,
      { lang: 'tr' },
    )
  }

  it('shows the first wrong field in the screen language', () => {
    page()
    act(() => screen.getByRole('button', { name: 'Send' }).click())
    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('Bu alanı doldurun.')
    const name = screen.getByLabelText('Name')
    expect(name).toHaveFocus()
    expect(name).toHaveAttribute('aria-invalid', 'true')
    expect(name).toHaveAttribute('aria-describedby', alert.id)
  })

  it('goes when the field changes and frees it', () => {
    page()
    act(() => screen.getByRole('button', { name: 'Send' }).click())
    const name = screen.getByLabelText('Name')
    fireEvent.input(name, { target: { value: 'Ada' } })
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(name).not.toHaveAttribute('aria-invalid')
  })

  it('names the limit and a field own expectation', () => {
    page()
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Ada' } })
    act(() => screen.getByRole('button', { name: 'Send' }).click())
    expect(screen.getByRole('alert')).toHaveTextContent('En az 15 olmalı.')
    fireEvent.change(screen.getByLabelText('Minutes'), { target: { value: '30' } })
    act(() => screen.getByRole('button', { name: 'Send' }).click())
    expect(screen.getByRole('alert')).toHaveTextContent('Two letters')
  })
})
