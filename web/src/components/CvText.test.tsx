import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { renderWithProviders } from '../test/render'
import { CvText } from './CvText'

// The identity marks of a CV text drawn as chips in the screen's language,
// the rest of the text left as it is.
describe('the text of a CV', () => {
  it('draws each identity mark as a chip in the language', () => {
    renderWithProviders(<CvText text={'[NAME]\n[EMAIL] | [PERSON]'} />, { lang: 'tr' })
    const chips = [...document.querySelectorAll('.id-mark')].map((chip) => chip.textContent)
    expect(chips).toEqual(['ad gizli', 'e-posta gizli', 'başka bir kişi gizli'])
    expect(document.body.textContent).not.toContain('[')
  })

  it('keeps other brackets and shows hidden characters', () => {
    renderWithProviders(<CvText text={'Skills [Python] a​b'} />)
    expect(screen.getByText(/Skills \[Python\] a⟦U\+200B⟧b/)).toBeInTheDocument()
    expect(document.querySelector('.id-mark')).toBeNull()
  })
})
