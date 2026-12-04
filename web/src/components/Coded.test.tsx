import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Coded } from './Coded'

describe('Coded', () => {
  it('shows the parts between backticks as code', () => {
    const { container } = render(<Coded text="Is `task api` running?" />)
    expect(container.querySelector('code')?.textContent).toBe('task api')
    expect(container.textContent).toBe('Is task api running?')
  })

  it('leaves a lone backtick as it is', () => {
    const { container } = render(<Coded text="a `b `c` d" />)
    expect(container.querySelectorAll('code')).toHaveLength(1)
    expect(container.querySelector('code')?.textContent).toBe('b ')
    expect(container.textContent).toBe('a b c` d')
  })

  it('keeps markup in a part as text', () => {
    const { container } = render(<Coded text="`<b>x</b>`" />)
    expect(container.querySelector('b')).toBeNull()
    expect(container.querySelector('code')?.textContent).toBe('<b>x</b>')
  })
})
