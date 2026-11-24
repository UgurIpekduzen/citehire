import { screen } from '@testing-library/react'
import { Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'
import type { Judgement, RankedCandidate } from './api/client'
import { PlaceLine } from './components/PlaceLine'
import { Candidate } from './pages/Candidate'
import { FakeApi, renderWithProviders } from './test/render'

// Text that a CV, a model answer, a quote or a typed field could carry to
// attack the page that shows it. The rule: no script runs, no element comes
// out of the text, no link with a script address is made, and the text is
// shown as the text it is.
const HTML = '<script>window.__pwned = 1</script><img src=x onerror="window.__pwned = 1">'
const MARKDOWN = '[click me](javascript:window.__pwned=1) **bold** `code` <a href="javascript:1">x</a>'
const BIDI = 'Python\u202E1000-C\u202C and ​hidden'
const LONG = 'A'.repeat(20000)
const HOSTILE_CV = [HTML, MARKDOWN, BIDI, LONG].join('\n')

function item(skill: string, quote: string): Judgement {
  return { skill, importance: 'required', status: 'met', quote, note: '' }
}

const RANKED: RankedCandidate = {
  rank: 1,
  pseudonym: 'C-1001',
  score: 0.8,
  coverage: 0.8,
  similarity: 0.5,
  applied: false,
  judgements: [item('Python', HTML), item('SQL', MARKDOWN), item('Docker', BIDI)],
}

async function showCandidate(content: string, evidence = HTML) {
  const api = new FakeApi()
  api.ranking = [RANKED]
  api.answer = { answer: 'yes', evidence, reason: null }
  await api.uploadPosting('text')
  api.readCv = async (pseudonym: string) => ({ pseudonym, content })
  const view = renderWithProviders(
    <Routes>
      <Route path="/candidate/:pseudonym" element={<Candidate api={api} />} />
    </Routes>,
    { route: '/candidate/C-1001', posting: 'P-1' },
  )
  await screen.findByRole('heading', { name: 'C-1001' }).catch(() => screen.findByText('C-1001'))
  return view
}

function nothingMade(root: HTMLElement) {
  expect(root.querySelector('script')).toBeNull()
  expect(root.querySelector('img')).toBeNull()
  expect(root.querySelector('iframe, object, embed')).toBeNull()
  expect(root.querySelector('[onerror], [onclick], [onload]')).toBeNull()
  expect(root.querySelector('a[href^="javascript:"]')).toBeNull()
  expect((window as unknown as { __pwned?: number }).__pwned).toBeUndefined()
}

beforeEach(() => {
  delete (window as unknown as { __pwned?: number }).__pwned
})

describe('a hostile CV and hostile quotes on the candidate page', () => {
  it('makes no element and runs nothing', async () => {
    const { container } = await showCandidate(HOSTILE_CV)
    nothingMade(container)
  })

  it('shows the markup as text', async () => {
    const { container } = await showCandidate(HOSTILE_CV)
    const content = container.querySelector('pre.content')?.textContent ?? ''
    expect(content).toContain('<script>window.__pwned = 1</script>')
    expect(content).toContain('[click me](javascript:window.__pwned=1)')
  })

  it('shows a reversing and a zero-width character as marks', async () => {
    const { container } = await showCandidate(HOSTILE_CV)
    const content = container.querySelector('pre.content')?.textContent ?? ''
    expect(content).toContain('⟦U+202E⟧')
    expect(content).toContain('⟦U+200B⟧')
    expect(content).not.toContain('\u202E')
  })

  it('keeps a very long word in the text', async () => {
    const { container } = await showCandidate(HOSTILE_CV)
    expect(container.querySelector('pre.content')?.textContent).toContain(LONG)
  })
})

describe('the place of a meeting', () => {
  function place(text: string, ownServer = false) {
    return renderWithProviders(<PlaceLine place={text} ownServer={ownServer} />)
  }

  it('makes no link of a script address', () => {
    const { container } = place('javascript:window.__pwned=1')
    expect(container.querySelector('a')).toBeNull()
    nothingMade(container)
  })

  it('makes no link of a data or file address', () => {
    for (const address of ['data:text/html,<script>1</script>', 'file:///etc/passwd', 'vbscript:x']) {
      expect(place(address).container.querySelector('a')).toBeNull()
    }
  })

  it('keeps a https address as a link that opens safely', () => {
    const { container } = place('https://example.org/room')
    const link = container.querySelector('a')
    expect(link?.getAttribute('href')).toBe('https://example.org/room')
    expect(link?.getAttribute('rel')).toContain('noopener')
  })

  it('keeps an address with markup in it as an attribute value, not as markup', () => {
    const { container } = place('https://example.org/"><script>window.__pwned=1</script>')
    expect(container.querySelector('script')).toBeNull()
    expect(container.querySelectorAll('a').length).toBe(1)
  })

  it('shows a reversing character in a typed place as a mark', () => {
    const { container } = place('Room \u202E4')
    expect(container.textContent).toContain('⟦U+202E⟧')
  })
})
