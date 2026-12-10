// The seven screens, end to end, in both languages: a person adds CVs, writes
// the job and approves its requirements, reads the shortlist, opens a card
// and asks about the candidate, proposes an interview, approves and sends
// it, and looks at the status. The API is the in-memory one of the tests.
// After every step the page is checked for a raw key, a {value} that was not
// filled and an undefined, in the language it is in.

import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import App from './App'
import type { Judgement } from './api/client'
import type { Lang } from './i18n/lang'
import { dictionaries } from './locales'
import { sampleFiles } from './test/sampleCvs'
import { FakeApi, HEALTHY, renderWithProviders } from './test/render'

const POSTING = 'We need a backend engineer. Required: Python, 3 years; SQL. Preferred: Docker.'

function text(lang: Lang, key: string, params: Record<string, string | number> = {}): string {
  return dictionaries[lang][key].replace(/\{(\w+)\}/g, (whole, name: string) =>
    name in params ? String(params[name]) : whole,
  )
}

// What a screen must never show: the name of a text, a {value} left in it,
// or the leftovers of a missing value.
function expectClean() {
  const page = document.body.textContent ?? ''
  expect(page).not.toMatch(/\b(common|pool|job|shortlist|candidate|approvals|status)\.[a-z]+[A-Za-z_.]*\b(?!\/)/)
  expect(page).not.toMatch(/\{\w+\}/)
  expect(page).not.toMatch(/undefined|NaN|\[object/)
}

function judgement(skill: string, importance: Judgement['importance'], quote: string): Judgement {
  return { skill, importance, status: 'met', quote, note: '' }
}

async function journey(lang: Lang) {
  const t = (key: string, params?: Record<string, string | number>) => text(lang, key, params)
  const api = new FakeApi()
  api.health = { ...HEALTHY, mode: { data: 'real', cloud_paused: false } }
  const user = userEvent.setup()
  renderWithProviders(<App />, { lang, api, token: 'a-key', route: '/pool' })
  const nav = (key: string) =>
    user.click(
      within(screen.getByRole('navigation', { name: t('common.nav.label') })).getByRole('link', {
        name: t(key),
      }),
    )
  const thumb = () => document.querySelector('.nav-thumb')?.getAttribute('data-active')

  // 1. The CV pool (the second item of the menu; the job screen is the first).
  expect(await screen.findByRole('heading', { level: 1, name: t('pool.title') })).toBeInTheDocument()
  expect(thumb()).toBe('1')
  await user.click(screen.getByRole('button', { name: t('pool.add.open') }))
  await user.upload(screen.getByLabelText(t('pool.add.files')), sampleFiles())
  await user.click(screen.getByRole('button', { name: t('pool.stage.start', { count: 6 }) }))
  expect(await screen.findByText(t('pool.add.done', { count: 6 }))).toBeInTheDocument()
  const pool = await api.listCvs()
  expect(pool).toHaveLength(6)
  const best = pool[0].pseudonym
  api.ranking = pool.map((cv, index) => ({
    rank: index + 1,
    pseudonym: cv.pseudonym,
    score: 0.9 - index * 0.1,
    coverage: 0.9 - index * 0.1,
    similarity: 0.5,
    applied: false,
    judgements: [judgement('Python', 'required', 'Backend developer'), judgement('SQL', 'required', 'PostgreSQL')],
  }))
  api.answer = { answer: 'yes', evidence: 'Backend developer', reason: null }
  expectClean()

  // 2. The job and its requirements.
  await nav('common.nav.job')
  expect(await screen.findByRole('heading', { level: 1, name: t('job.title') })).toBeInTheDocument()
  expect(thumb()).toBe('0')
  await user.click(screen.getByLabelText(t('job.text.label')))
  await user.paste(POSTING)
  await user.click(screen.getByRole('button', { name: t('job.extract') }))
  expect(await screen.findByText(t('job.req.years', { skill: 'Python', years: 3 }))).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: t('job.req.remove', { skill: 'Docker' }) }))
  expectClean()
  await user.click(screen.getByRole('button', { name: t('job.approve') }))

  // 3. The shortlist.
  expect(await screen.findByRole('heading', { level: 1, name: t('shortlist.top', { count: 5 }) })).toBeInTheDocument()
  expect(thumb()).toBe('2')
  expect(api.confirmed).toHaveLength(1)
  expectClean()

  // 4. The card, and a question about the candidate.
  await user.click(screen.getByRole('link', { name: t('shortlist.card.label', { pseudonym: best }) }))
  expect(await screen.findByRole('heading', { level: 1, name: best })).toBeInTheDocument()
  expect(thumb()).toBe('2')
  await user.click(screen.getByRole('button', { name: t('candidate.ask.open') }))
  await user.type(screen.getByLabelText(t('candidate.ask.label')), 'Anything?')
  await user.click(screen.getByRole('button', { name: t('candidate.ask.submit') }))
  expect(await screen.findByText(t('candidate.answer.yes'))).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: t('candidate.ask.close') }))
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expectClean()

  // 5. The approval queue: propose, approve and send.
  await user.click(screen.getByRole('link', { name: t('candidate.decision.invite') }))
  expect(await screen.findByRole('heading', { level: 1, name: t('approvals.title') })).toBeInTheDocument()
  expect(thumb()).toBe('3')
  await waitFor(() => expect(screen.getByLabelText(t('approvals.new.candidate'))).toHaveValue(best))
  // The recruiter asks; the decision is not offered to that role, so the
  // tab is switched to the hiring manager for it.
  const switchTo = async (from: 'recruiter' | 'manager', to: 'recruiter' | 'manager') => {
    await user.click(screen.getByRole('button', { name: t('common.role.change', { role: t(`common.role.${from}`) }) }))
    await user.click(screen.getByRole('button', { name: t(`common.role.${to}.start`) }))
  }
  await user.click(screen.getByRole('button', { name: t('approvals.new.submit') }))
  expect(await screen.findByText(t('approvals.new.done', { pseudonym: best }))).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: t('approvals.approve') })).not.toBeInTheDocument()
  await switchTo('recruiter', 'manager')
  await user.click(await screen.findByRole('button', { name: t('approvals.approve') }))
  const card = await screen.findByRole('article', { name: best })
  expect(await within(card).findByText(t('approvals.state.sent'), { selector: '.chip' })).toBeInTheDocument()
  expect(api.sends).toEqual([1])
  expect(api.approvals[0].requested_by).toBe('recruiter')
  expect(api.decisions).toEqual([[1, true, 'manager']])
  expectClean()
  await switchTo('manager', 'recruiter')

  // 6. The interviews: the invitation that was sent can be moved.
  await nav('common.nav.interviews')
  expect(await screen.findByRole('heading', { level: 1, name: t('interviews.title') })).toBeInTheDocument()
  expect(thumb()).toBe('4')
  // The calendar opens on the week of the meeting; picking it opens a box.
  await user.click(await screen.findByRole('button', { name: new RegExp(`^${best},`) }))
  // The meeting opens in a box beside it; a new time is asked in a window
  // of its own, which closes once the change is in the queue.
  const box = await screen.findByRole('dialog', { name: best })
  await user.click(within(box).getByRole('button', { name: t('interviews.reschedule') }))
  const change = await screen.findByRole('dialog', { name: t('interviews.form.title', { pseudonym: best }) })
  await user.click(within(change).getByRole('button', { name: t('interviews.form.submit') }))
  expect(await screen.findByText(t('interviews.done.reschedule', { pseudonym: best }))).toBeInTheDocument()
  await user.click(await screen.findByRole('button', { name: new RegExp(`^${best},`) }))
  const again = await screen.findByRole('dialog', { name: best })
  expect(within(again).getByText(t('interviews.state.waiting'))).toBeInTheDocument()
  expect(api.approvals.map((a) => a.action)).toEqual(['invitation', 'reschedule'])
  expectClean()

  // 7. The status.
  await nav('common.nav.status')
  expect(await screen.findByRole('heading', { level: 1, name: t('status.title') })).toBeInTheDocument()
  expect(thumb()).toBe('5')
  expect(await screen.findByText(t('status.banner.ok.title'))).toBeInTheDocument()
  expectClean()
}

describe('the check for raw text', () => {
  it('catches a raw key, an unfilled value and a leftover', () => {
    for (const bad of ['pool.title', 'Hello {name}', 'about undefined', 'NaN CVs']) {
      document.body.textContent = bad
      expect(expectClean).toThrow()
    }
    document.body.textContent = 'A clean page with /health and task api.'
    expect(expectClean).not.toThrow()
  })
})

// A walk through all seven screens is many steps: run with the other test
// files it took 4.6 s of the default 5 before the calendar's box added one
// more step (2026-12-06), so it has a limit of its own.
const JOURNEY_MS = 15_000

describe('the seven screens end to end', () => {
  it('work in English', async () => {
    await journey('en')
  }, JOURNEY_MS)

  it('work in Turkish', async () => {
    await journey('tr')
  }, JOURNEY_MS)
})

describe('the status screen in every state, in both languages', () => {
  const states: [string, Partial<typeof HEALTHY>][] = [
    ['everything up', {}],
    ['an optional service down', { status: 'degraded', components: HEALTHY.components.map((c) => (c.id === 'traces' ? { ...c, status: 'down' as const } : c)) }],
    ['a core service down', { status: 'down', components: HEALTHY.components.map((c) => (c.id === 'model' ? { ...c, status: 'down' as const, facts: { name: 'qwen3:8b', pulled: false } } : c)) }],
    ['the model not loaded', { components: HEALTHY.components.map((c) => (c.id === 'model' ? { ...c, facts: { name: 'qwen3:8b', pulled: true, loaded: false, context: null, vram_mib: null } } : c)) }],
  ]
  for (const lang of ['en', 'tr'] as const) {
    for (const [name, change] of states) {
      it(`shows no raw text in ${lang} with ${name}`, async () => {
        const api = new FakeApi()
        api.health = { ...HEALTHY, ...change }
        renderWithProviders(<App />, { lang, route: '/status', api })
        expect(await screen.findByRole('heading', { level: 1, name: text(lang, 'status.title') })).toBeInTheDocument()
        await screen.findByText(/./, { selector: '.banner strong' })
        expectClean()
      })
    }
  }
})
