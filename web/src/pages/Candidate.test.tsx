import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import type { Approval, Judgement, RankedCandidate } from '../api/client'
import type { Role } from '../role/context'
import { FakeApi, renderWithProviders } from '../test/render'
import * as report from '../lib/report'
import { shownStatus } from '../lib/status'
import { Candidate } from './Candidate'

const CV = `[NAME]
[EMAIL] | [PHONE]

Backend developer, 5 years. Python and PostgreSQL.
Trained ranking models in PyTorch. Built three services with FastAPI.`

function item(
  skill: string,
  importance: Judgement['importance'],
  status: Judgement['status'],
  quote = '',
): Judgement {
  return { skill, importance, status, quote, note: '' }
}

const RANKED: RankedCandidate = {
  rank: 1,
  pseudonym: 'C-1001',
  score: 0.86,
  coverage: 0.86,
  similarity: 0.72,
  applied: false,
  judgements: [
    item('Python', 'required', 'met', 'Python and PostgreSQL'),
    item('FastAPI', 'required', 'met', 'three services with FastAPI'),
    item('Docker', 'preferred', 'partial', 'Backend developer, 5 years'),
    item('AWS', 'preferred', 'unknown'),
    item('Leadership', 'preferred', 'not_met', 'Trained ranking models'),
  ],
}

async function setup(
  lang: 'tr' | 'en' = 'en',
  ranking: RankedCandidate[] = [RANKED],
  route = '/candidate/C-1001',
  seed: (api: FakeApi) => void = () => {},
  role: Role = 'recruiter',
) {
  const api = new FakeApi()
  api.ranking = ranking
  await api.uploadPosting('text')
  seed(api)
  // The fake API keeps a CV under the pseudonym, as the real one does.
  api.readCv = async (pseudonym: string) => ({ pseudonym, content: CV })
  renderWithProviders(
    <Routes>
      <Route path="/candidate/:pseudonym" element={<Candidate api={api} />} />
      <Route path="/shortlist" element={<p>the shortlist</p>} />
    </Routes>,
    { lang, route, posting: 'P-1', api, role },
  )
  return { api, user: userEvent.setup() }
}

describe('the record of a candidate', () => {
  it('is read from the API and saved as a file', async () => {
    const saved = vi.spyOn(report, 'saveFile').mockImplementation(() => {})
    const { api, user } = await setup()
    const read = vi.spyOn(api, 'readRecord')
    await user.click(await screen.findByRole('button', { name: 'Download the record' }))
    expect(read).toHaveBeenCalledWith('P-1', 'C-1001')
    await waitFor(() => expect(saved).toHaveBeenCalledOnce())
    const [name, text] = saved.mock.calls[0]
    expect(name).toBe('citehire-C-1001.md')
    expect(text).toContain('Evaluation record of a candidate')
    saved.mockRestore()
  })
})

// Opens the panel of questions from the head of the card.
async function openAsk(user: ReturnType<typeof userEvent.setup>) {
  await screen.findByRole('heading', { level: 1, name: 'C-1001' })
  await user.click(screen.getByRole('button', { name: 'Ask a question' }))
}

// The rows of evidence, without the headings of the two groups.
async function evidenceRows() {
  return (await screen.findAllByRole('listitem')).filter((row) =>
    row.classList.contains('evidence-row'),
  )
}

// An invitation of this candidate in the fake queue, changed as a test needs.
function invitation(api: FakeApi, change: Partial<Approval>): Approval {
  const made: Approval = {
    id: api.approvals.length + 1,
    pseudonym: 'C-1001',
    action: 'invitation',
    requested_by: 'interface',
    reason: 'first interview',
    status: 'approved',
    decided_by: 'Selin',
    note: null,
    starts_at: '2026-12-10T07:00:00Z',
    minutes: 45,
    location: 'Room 2',
    language: 'en',
    own_server: false,
    sent: true,
    parent_id: null,
    requested_at: '2026-12-01T07:00:00Z',
    decided_at: '2026-12-01T08:00:00Z',
    completed_at: '2026-12-01T08:00:00Z',
    ...change,
  }
  api.approvals.push(made)
  return made
}

describe('the candidate card', () => {
  it('shows the pseudonym, the rank and the blind evaluation note', async () => {
    await setup()
    expect(await screen.findByRole('heading', { level: 1, name: 'C-1001' })).toBeInTheDocument()
    expect(screen.getByText('Rank 1 of 1')).toBeInTheDocument()
    expect(screen.getByText('Identity hidden · blind evaluation')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Score 86' })).toBeInTheDocument()
  })

  it('warns that the years may be unknown when dates stand apart', async () => {
    await setup('en', [{ ...RANKED, dates_apart: true }])
    expect(await screen.findByText('Dates apart')).toBeInTheDocument()
    expect(screen.getByText(/Requirements shown as unknown: 1. Check their years/)).toBeInTheDocument()
  })

  it('shows no dates apart warning on an ordinary card', async () => {
    await setup()
    await screen.findByRole('heading', { level: 1, name: 'C-1001' })
    expect(screen.queryByText('Dates apart')).not.toBeInTheDocument()
  })

  it('explains the score from its parts', async () => {
    await setup()
    const part = (await screen.findByText('Requirements met')).parentElement as HTMLElement
    expect(within(part).getByText('0.86')).toBeInTheDocument()
    // The counts are not repeated here: the list of evidence below holds them.
    expect(within(part).queryByText(/partly/)).not.toBeInTheDocument()
    const similarity = screen.getByText('Text similarity').parentElement as HTMLElement
    expect(within(similarity).getByText('0.72')).toBeInTheDocument()
    // The similarity does not count (its weight is 0): no share is shown, and
    // the tip on its label says why.
    expect(within(similarity).queryByText(/of the score/)).not.toBeInTheDocument()
    expect(screen.getByText('Text similarity')).toHaveAttribute('data-tip', expect.stringContaining('its share is 0%'))
  })

  it('explains each tile in a tip on its label', async () => {
    await setup()
    const total = await screen.findByText('Total')
    expect(total).toHaveAttribute('data-tip', expect.stringMatching(/the same judgements always give the same score/))
    expect(screen.queryByRole('button', { name: /^Explanation:/ })).not.toBeInTheDocument()
  })

  it('shows the share of the similarity when it counts in the score', async () => {
    const api = new FakeApi()
    api.ranking = [RANKED]
    const posting = await api.uploadPosting('text')
    posting.weights.similarity = 0.25
    api.readCv = async (pseudonym: string) => ({ pseudonym, content: CV })
    renderWithProviders(
      <Routes>
        <Route path="/candidate/:pseudonym" element={<Candidate api={api} />} />
      </Routes>,
      { route: '/candidate/C-1001', posting: 'P-1' },
    )
    expect(await screen.findByText('25% of the score')).toBeInTheDocument()
  })

  it('lets the keyboard reach the tile tips', async () => {
    await setup()
    const coverage = await screen.findByText('Requirements met')
    expect(coverage).toHaveAttribute('tabindex', '0')
    expect(coverage).toHaveAttribute('data-tip', expect.stringMatching(/weighted by importance/))
  })

  it('keeps the evidence in a box that scrolls and takes the keyboard', async () => {
    await setup()
    const rows = (await screen.findAllByRole('listitem')).filter((row) =>
      row.classList.contains('evidence-row'),
    )
    const list = rows[0].closest('ul') as HTMLElement
    expect(list).toHaveClass('scroll-y')
    expect(list).toHaveAttribute('tabindex', '0')
  })

  it('shows a quote beside every claim and none for what is unknown', async () => {
    await setup()
    const rows = (await screen.findAllByRole('listitem')).filter((row) =>
      row.classList.contains('evidence-row'),
    )
    expect(rows).toHaveLength(5)
    const python = rows[0]
    expect(within(python).getByText('Meets')).toBeInTheDocument()
    expect(within(python).getByText('Python and PostgreSQL')).toBeInTheDocument()
    expect(within(rows[2]).getByText('Partly')).toBeInTheDocument()
    expect(within(rows[4]).getByText('Does not meet')).toBeInTheDocument()
    const aws = rows[3]
    expect(within(aws).getByText('Unknown')).toBeInTheDocument()
    expect(within(aws).getByText('No information found in the CV')).toBeInTheDocument()
    expect(aws.querySelector('q')).toBeNull()
    // Every finding that is shown carries a quote.
    for (const row of rows.filter((r) => !within(r).queryByText('Unknown'))) {
      expect(row.querySelector('q')?.textContent?.trim()).toBeTruthy()
    }
  })

  it('never shows a claim without a quote', () => {
    expect(shownStatus(item('X', 'required', 'met', ''))).toBe('unknown')
    expect(shownStatus(item('X', 'required', 'not_met', '   '))).toBe('unknown')
    expect(shownStatus(item('X', 'required', 'met', 'a quote'))).toBe('met')
    expect(shownStatus(item('X', 'required', 'unknown'))).toBe('unknown')
  })

  it('turns a quoteless claim from the API into an unknown with a note', async () => {
    const odd: RankedCandidate = {
      ...RANKED,
      judgements: [item('Python', 'required', 'met', '')],
    }
    await setup('en', [odd])
    const row = (await screen.findAllByRole('listitem')).find((r) =>
      r.classList.contains('evidence-row'),
    ) as HTMLElement
    expect(within(row).getByText('Unknown')).toBeInTheDocument()
    expect(
      within(row).getByText('No quote was found, so no claim is shown for this requirement.'),
    ).toBeInTheDocument()
    expect(within(row).queryByText('Meets')).not.toBeInTheDocument()
  })

  it('shows the warning of a judgement beside its quote', async () => {
    const warned: Judgement = {
      ...item('.NET', 'required', 'met', 'Works with .NET'),
      note: 'the years are stated apart from the thing: 11 of 15 years are shown with it',
    }
    await setup('en', [{ ...RANKED, judgements: [warned] }])
    const row = (await screen.findAllByRole('listitem')).find((r) =>
      r.classList.contains('evidence-row'),
    ) as HTMLElement
    expect(within(row).getByText('Meets')).toBeInTheDocument()
    expect(within(row).getByText(/Shown with it: 11 years, asked: 15/)).toHaveClass('judge-warn')
  })

  it('keeps the answer of a person about the years', async () => {
    const warned: Judgement = {
      ...item('.NET', 'required', 'met', 'Works with .NET'),
      note: 'the years are stated apart from the thing: 11 of 15 years are shown with it',
    }
    const { api, user } = await setup('en', [{ ...RANKED, judgements: [warned] }])
    expect(await screen.findByText('You answer as Recruiter.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Count as partly' }))
    expect(api.yearChecks).toEqual([['C-1001', '.NET', 'partial', 'recruiter']])
    expect(await screen.findByText('A person counted the years as partly met.')).toBeInTheDocument()
    expect(screen.getByText(/Shown with it: 11 years/)).not.toHaveClass('judge-warn')
    expect(screen.queryByText(/Verify it yourself/)).not.toBeInTheDocument()
  })

  it('marks the quotes in the CV', async () => {
    await setup()
    await screen.findByRole('heading', { level: 1, name: 'C-1001' })
    const marks = [...document.querySelectorAll('mark')].map((m) => m.textContent)
    expect(marks).toEqual([
      'Backend developer, 5 years',
      'Python and PostgreSQL',
      'Trained ranking models',
      'three services with FastAPI',
    ])
    // The identity marks are drawn as chips; the rest is the CV as it is.
    const shown = CV.replace('[NAME]', 'name hidden').replace('[EMAIL]', 'e-mail hidden').replace('[PHONE]', 'phone hidden')
    expect(document.querySelector('pre')?.textContent).toBe(shown)
  })

  it('shows no identity: the CV is the one without it', async () => {
    await setup()
    await screen.findByRole('heading', { level: 1, name: 'C-1001' })
    expect(document.querySelector('pre .id-mark')).toHaveTextContent('name hidden')
  })

  it('answers a question with a quote, marks it in the CV and writes the answer in the language', async () => {
    const { api, user } = await setup()
    api.answer = { answer: 'yes', evidence: 'in PyTorch', reason: null }
    await openAsk(user)
    await user.type(screen.getByLabelText('Question'), 'Did they ship services?')
    await user.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText('Yes.')).toBeInTheDocument()
    const quote = screen.getAllByText('in PyTorch').find((e) => e.tagName === 'Q') as HTMLElement
    expect(quote).toBeInTheDocument()
    expect(api.questions).toEqual(['Did they ship services?'])
    expect(screen.getByLabelText('Question')).toHaveValue('')
    expect([...document.querySelectorAll('mark')].map((m) => m.textContent)).toContain(
      'in PyTorch',
    )
  })

  it('says the CV does not say when the answer is unknown, and why when it was withheld', async () => {
    const { api, user } = await setup()
    api.answer = { answer: 'unknown', evidence: '', reason: 'the quote is not in this candidate’s CV' }
    await openAsk(user)
    await user.type(screen.getByLabelText('Question'), 'Do they know Rust?')
    await user.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText('The CV does not say.')).toBeInTheDocument()
    expect(screen.getByText('Why: the quote is not in this candidate’s CV')).toBeInTheDocument()
  })

  it('shows no reason for a kept answer and a known reason in the screen language', async () => {
    const { api, user } = await setup()
    api.answer = { answer: 'unknown', evidence: '', reason: 'kept' }
    await openAsk(user)
    await user.type(screen.getByLabelText('Question'), 'Do they know Rust?')
    await user.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText('The CV does not say.')).toBeInTheDocument()
    expect(screen.queryByText(/Why:/)).not.toBeInTheDocument()
    api.answer = { answer: 'unknown', evidence: '', reason: 'quote does not settle it' }
    await user.type(screen.getByLabelText('Question'), 'And Go?')
    await user.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText('Why: The quote does not settle the question.')).toBeInTheDocument()
  })

  it('opens the questions in a window and closes it', async () => {
    const { user } = await setup()
    await openAsk(user)
    const panel = screen.getByRole('dialog', { name: 'Candidate Questions' })
    expect(panel).toHaveClass('wide-dialog', 'ask-dialog')
    expect(screen.getByLabelText('Question')).toHaveFocus()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Ask a question' }))
    await user.click(screen.getByRole('button', { name: 'Close' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('keeps the answers when the panel opens again', async () => {
    const { api, user } = await setup()
    api.answer = { answer: 'yes', evidence: 'in PyTorch', reason: null }
    await openAsk(user)
    await user.type(screen.getByLabelText('Question'), 'PyTorch?')
    await user.click(screen.getByRole('button', { name: 'Ask' }))
    await screen.findByText('Yes.')
    await user.click(screen.getByRole('button', { name: 'Close' }))
    await user.click(screen.getByRole('button', { name: 'Ask a question' }))
    expect(screen.getByText('PyTorch?')).toBeInTheDocument()
  })

  it('does not answer a question about identity', async () => {
    const { api, user } = await setup()
    api.answer = { answer: 'refuse', evidence: '', reason: null }
    await openAsk(user)
    await user.type(screen.getByLabelText('Question'), 'What is their name?')
    await user.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText(/This question is not answered/)).toBeInTheDocument()
  })

  it('writes an example question into the box without asking', async () => {
    const { api, user } = await setup()
    await openAsk(user)
    const group = screen.getByRole('group', { name: 'Example questions' })
    const offered = within(group).getAllByRole('button')
    expect(offered.length).toBeGreaterThan(0)
    await user.click(offered[0])
    expect(screen.getByLabelText('Question')).toHaveValue(offered[0].textContent)
    expect(api.questions).toHaveLength(0)
  })

  it('shows the question at once and a sign while waiting', async () => {
    const { api, user } = await setup()
    let release = () => {}
    api.askHold = new Promise<void>((resolve) => {
      release = resolve
    })
    await openAsk(user)
    await user.type(screen.getByLabelText('Question'), 'Any Go?')
    await user.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText('Writing the answer')).toBeInTheDocument()
    expect(screen.getByText('Any Go?', { selector: '.bubble.you' })).toBeInTheDocument()
    expect(screen.getByLabelText('Question')).toHaveValue('')
    release()
    await waitFor(() => expect(screen.queryByText('Writing the answer')).not.toBeInTheDocument())
  })

  it('asks for a question before sending anything and reports a failure', async () => {
    const { api, user } = await setup()
    await openAsk(user)
    await user.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText('Write a question first.')).toBeInTheDocument()
    expect(api.questions).toHaveLength(0)
    api.askFails = true
    await user.type(screen.getByLabelText('Question'), 'Anything?')
    await user.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText(/the model server did not answer/)).toBeInTheDocument()
    expect(screen.getByLabelText('Question')).toHaveValue('Anything?')
  })

  it('goes back to the shortlist and on to the approvals', async () => {
    await setup()
    expect(await screen.findByRole('link', { name: '← Back to the shortlist' })).toHaveAttribute(
      'href',
      '/shortlist',
    )
    expect(screen.getByRole('link', { name: 'Propose an interview' })).toHaveAttribute(
      'href',
      // The posting the card was read for goes along, so the interview can
      // say what position it is for.
      '/approvals?candidate=C-1001&posting=P-1',
    )
    expect(screen.getByText(/No invitation is sent until you approve it/)).toBeInTheDocument()
  })

  it('groups the requirements and counts each status', async () => {
    await setup()
    expect(await screen.findByText('Required · 2')).toBeInTheDocument()
    expect(screen.getByText('Preferred · 3')).toBeInTheDocument()
    const legend = document.querySelector('.status-legend') as HTMLElement
    expect(legend).toHaveTextContent('2 met')
    expect(legend).toHaveTextContent('1 partly')
    expect(legend).toHaveTextContent('1 not met')
    expect(legend).toHaveTextContent('1 unknown')
    expect(screen.getByText(/required requirements met: 2 of 2/)).toBeInTheDocument()
  })

  it('cuts the list to one status and back', async () => {
    const { user } = await setup()
    const group = await screen.findByRole('group', { name: 'Requirements to show' })
    const names = within(group).getAllByRole('button').map((b) => b.textContent)
    expect(names).toEqual(['2 met', '1 partly', '1 not met', '1 unknown'])
    const unknown = within(group).getByRole('button', { name: '1 unknown' })
    await user.click(unknown)
    expect(unknown).toHaveAttribute('aria-pressed', 'true')
    const rows = await evidenceRows()
    expect(rows).toHaveLength(1)
    expect(within(rows[0]).getByText('AWS')).toBeInTheDocument()
    // The heading counts what is shown; an empty group goes.
    expect(screen.getByText('Preferred · 1')).toBeInTheDocument()
    expect(screen.queryByText(/Required ·/)).not.toBeInTheDocument()
    await user.click(unknown)
    expect(unknown).toHaveAttribute('aria-pressed', 'false')
    expect(await evidenceRows()).toHaveLength(5)
  })

  it('cuts the list from a part of the bar', async () => {
    const { user } = await setup()
    await screen.findByRole('group', { name: 'Requirements to show' })
    const part = document.querySelector('.status-bar .status-met') as HTMLElement
    expect(part).toHaveAttribute('data-tip', '2 met')
    await user.click(part)
    expect(await evidenceRows()).toHaveLength(2)
    expect(screen.getByRole('button', { name: '2 met' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('unmarks a picked requirement the filter hides', async () => {
    const { user } = await setup()
    // Python is picked when the card opens and its quote is marked.
    expect(await screen.findByText('Python and PostgreSQL', { selector: 'mark' })).toHaveClass('current')
    await user.click(screen.getByRole('button', { name: '1 unknown' }))
    expect(document.querySelector('mark.current')).toBeNull()
    expect(document.querySelector('.evidence-row.picked')).toBeNull()
    await user.click(screen.getByRole('button', { name: '1 unknown' }))
    expect(screen.getByText('Python and PostgreSQL', { selector: 'mark' })).toHaveClass('current')
  })

  it('offers no filter with one status only', async () => {
    await setup('en', [
      {
        ...RANKED,
        judgements: [item('Python', 'required', 'met', 'Python and PostgreSQL')],
      },
    ])
    await screen.findByText('1 met')
    expect(screen.queryByRole('group', { name: 'Requirements to show' })).not.toBeInTheDocument()
    expect(document.querySelector('.status-bar button')).toBeNull()
  })

  it('offers the filter when nothing is met', async () => {
    await setup('en', [
      {
        ...RANKED,
        judgements: [
          item('Sales', 'required', 'not_met', 'Trained ranking models'),
          item('CRM', 'required', 'unknown'),
        ],
      },
    ])
    expect(
      await screen.findByText(/This CV meets none of the requirements of the job/),
    ).toHaveTextContent('the CV says nothing of 1, the CV clearly does not meet 1')
    const group = screen.getByRole('group', { name: 'Requirements to show' })
    expect(within(group).getAllByRole('button').map((b) => b.textContent)).toEqual([
      '1 not met',
      '1 unknown',
    ])
  })

  it('marks the picked requirement in the CV', async () => {
    const { user } = await setup()
    const rows = await evidenceRows()
    // The first quoted requirement is picked when the card opens.
    expect(rows[0]).toHaveClass('picked')
    expect(document.querySelector('mark.current')).toHaveTextContent('Python and PostgreSQL')
    await user.click(within(rows[1]).getByRole('button'))
    expect(rows[1]).toHaveClass('picked')
    expect(document.querySelector('mark.current')).toHaveTextContent('three services with FastAPI')
  })

  it('says when a requirement has no place in the CV', async () => {
    const { user } = await setup()
    const rows = await evidenceRows()
    await user.click(within(rows[3]).getByRole('button'))
    expect(screen.getByText('No place in the CV was found for this requirement.')).toBeInTheDocument()
    expect(document.querySelector('mark.current')).toBeNull()
  })

  it('leads to the requirements whose years wait', async () => {
    const warned: Judgement = {
      ...item('.NET', 'preferred', 'met', 'Works with .NET'),
      note: 'the years are stated apart from the thing: 11 of 15 years are shown with it',
    }
    const { user } = await setup('en', [{ ...RANKED, judgements: [...RANKED.judgements, warned] }])
    expect(await screen.findByText(/The years of 1 requirement need checking/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Show' }))
    const rows = await evidenceRows()
    expect(rows[5]).toHaveClass('picked', 'waits')
  })

  it('names the CV this one repeats', async () => {
    await setup('en', [{ ...RANKED, duplicate_of: 'C-0999' }])
    const chip = await screen.findByRole('link', { name: 'Nearly the same CV as C-0999' })
    expect(chip).toHaveAttribute('href', '/candidate/C-0999')
    expect(chip).toHaveAttribute('data-tip', expect.stringContaining('nearly the same as those of C-0999'))
  })

  it('shows a protected line faded, with what it states', async () => {
    const at = CV.indexOf('Backend')
    await setup('en', [RANKED], '/candidate/C-1001', (api) =>
      api.leftOut.set('C-1001', { left_out: [[at, at + 7]], left_out_categories: ['marital_status', 'x'] }),
    )
    expect(
      await screen.findByText(/^What the CV says about marital status, x is a protected characteristic/),
    ).toBeInTheDocument()
    const faded = document.querySelector('.cv-text .left-out') as HTMLElement
    expect(faded).toHaveTextContent('Backend')
    expect(faded).toHaveAttribute('data-tip', expect.stringContaining('left out of the assessment'))
  })

  it('says nothing is left out when nothing is', async () => {
    await setup()
    await screen.findByRole('heading', { level: 1, name: 'C-1001' })
    expect(screen.queryByText(/protected characteristic/)).not.toBeInTheDocument()
    expect(document.querySelector('.cv-text .left-out')).toBeNull()
  })

  it('shows no repeat mark on an ordinary card', async () => {
    await setup()
    await screen.findByRole('heading', { level: 1, name: 'C-1001' })
    expect(screen.queryByText(/same CV as/)).not.toBeInTheDocument()
  })

  it('says when no interview was proposed', async () => {
    await setup()
    const strip = await screen.findByRole('region', { name: 'Interviews' })
    expect(await within(strip).findByText('No interview proposed yet')).toBeInTheDocument()
    expect(within(strip).queryByRole('link')).not.toBeInTheDocument()
  })

  it('shows the last interview and opens it in the queue', async () => {
    await setup('en', [RANKED], '/candidate/C-1001', (api) => {
      const first = invitation(api, {})
      invitation(api, { action: 'cancel', parent_id: first.id })
    })
    const strip = await screen.findByRole('region', { name: 'Interviews' })
    expect(await within(strip).findByText('Cancelled')).toBeInTheDocument()
    expect(within(strip).getByRole('link', { name: 'Open in the queue' })).toHaveAttribute(
      'href',
      '/approvals?request=1',
    )
  })

  it('puts an invitation that waits before the sent ones', async () => {
    await setup('en', [RANKED], '/candidate/C-1001', (api) => {
      invitation(api, {})
      invitation(api, { status: 'pending', sent: false, decided_by: null, completed_at: null })
    })
    const strip = await screen.findByRole('region', { name: 'Interviews' })
    expect(await within(strip).findByText('Invitation waits for approval')).toBeInTheDocument()
    expect(within(strip).getByText('+1 earlier')).toBeInTheDocument()
    expect(within(strip).getByRole('link', { name: 'Open in the queue' })).toHaveAttribute(
      'href',
      '/approvals?request=2',
    )
  })

  it('says when the interviews could not be read', async () => {
    await setup('en', [RANKED], '/candidate/C-1001', (api) => {
      api.listInterviews = async () => {
        throw new Error('down')
      }
    })
    const strip = await screen.findByRole('region', { name: 'Interviews' })
    expect(await within(strip).findByText('The interviews could not be read.')).toBeInTheDocument()
  })

  it('reports an unknown candidate', async () => {
    const api = new FakeApi()
    await api.uploadPosting('text')
    renderWithProviders(
      <Routes>
        <Route path="/candidate/:pseudonym" element={<Candidate api={api} />} />
      </Routes>,
      { route: '/candidate/C-NONE', posting: 'P-1' },
    )
    expect(await screen.findByText(/There is no CV with this code/)).toBeInTheDocument()
  })

  it('sends a visitor with no job to the job screen', async () => {
    const api = new FakeApi()
    renderWithProviders(
      <Routes>
        <Route path="/candidate/:pseudonym" element={<Candidate api={api} />} />
      </Routes>,
      { route: '/candidate/C-1001', posting: null },
    )
    expect(screen.getByRole('link', { name: 'Go to the job' })).toHaveAttribute('href', '/')
  })

  it('is written in Turkish too', async () => {
    const { api, user } = await setup('tr')
    api.answer = { answer: 'no', evidence: 'Python and PostgreSQL', reason: null }
    expect(await screen.findByText('Skorun Dökümü')).toBeInTheDocument()
    expect(screen.getByText('Sıra 1 / 1')).toBeInTheDocument()
    expect(screen.getAllByText('Karşılıyor', { selector: '.chip' })).toHaveLength(2)
    expect(screen.getByText('CV’de bilgi bulunamadı')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Soru sorun' }))
    await user.type(screen.getByLabelText('Soru'), 'Bir soru')
    await user.click(screen.getByRole('button', { name: 'Sorun' }))
    expect(await screen.findByText('Hayır.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Görüşme önerin' })).toBeInTheDocument()
  })
})

describe('the candidate card opened from the cut list', () => {
  it('reads the card in the list of the applicants and goes back to it', async () => {
    const { api } = await setup('en', [{ ...RANKED, applied: true }], '/candidate/C-1001?scope=applicants')
    await screen.findByRole('heading', { level: 1, name: 'C-1001' })
    expect(api.cardReads).toEqual([true])
    expect(screen.getByRole('link', { name: /Back to the shortlist/ })).toHaveAttribute(
      'href',
      '/shortlist?scope=applicants',
    )
  })

  it('reads the card in the whole pool when nothing was cut', async () => {
    const { api } = await setup()
    await screen.findByRole('heading', { level: 1, name: 'C-1001' })
    expect(api.cardReads).toEqual([false])
    expect(screen.getByRole('link', { name: /Back to the shortlist/ })).toHaveAttribute(
      'href',
      '/shortlist',
    )
  })
})

// A candidate who meets none of the required requirements.
const NONE_REQUIRED: RankedCandidate = {
  ...RANKED,
  score: 0.2,
  judgements: [
    item('Python', 'required', 'unknown'),
    item('FastAPI', 'required', 'not_met', 'Built three services'),
    item('Docker', 'preferred', 'partial', 'Backend developer, 5 years'),
  ],
}

const RESERVE = {
  reserved_by: 'Ayşe',
  reserved_at: '2026-12-03T11:20:00Z',
  note: 'No AWS; look again later.',
}

describe('the reserve on the candidate card', () => {
  it('offers to put on reserve beside the invitation', async () => {
    await setup()
    await screen.findByRole('heading', { level: 1, name: 'C-1001' })
    expect(screen.getByRole('button', { name: 'Put on reserve' })).toHaveClass('ghost')
    expect(screen.getByRole('link', { name: 'Propose an interview' })).toHaveClass('primary')
    expect(screen.queryByText('On reserve')).not.toBeInTheDocument()
  })

  it('leads with the reserve when no required one is met', async () => {
    await setup('en', [NONE_REQUIRED])
    await screen.findByRole('heading', { level: 1, name: 'C-1001' })
    expect(screen.getByRole('button', { name: 'Put on reserve' })).toHaveClass('primary')
    // Proposing stays possible: a person decides.
    expect(screen.getByRole('link', { name: 'Propose an interview' })).toHaveClass('ghost')
    expect(screen.getByText(/meets none of the required requirements/)).toBeInTheDocument()
  })

  it('puts the candidate on reserve with a note', async () => {
    // A copy: the fake API keeps the reserve on the candidate it is given.
    const { api, user } = await setup('en', [{ ...RANKED }])
    await user.click(await screen.findByRole('button', { name: 'Put on reserve' }))
    const dialog = screen.getByRole('dialog', { name: 'Put C-1001 on reserve?' })
    expect(within(dialog).getByText('Kept in the name of Recruiter.')).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText('Note (optional)'), '  No AWS yet  ')
    await user.click(within(dialog).getByRole('button', { name: 'Put them on reserve' }))
    expect(api.reserves).toEqual([['C-1001', 'recruiter', 'No AWS yet']])
    expect(await screen.findByText('On reserve')).toHaveClass('chip', 'reserve')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    // Who and the note are in the chip's tip, not in the head.
    expect(screen.queryByText(/Put on reserve by Recruiter ·/)).not.toBeInTheDocument()
    const chip = screen.getByText('On reserve')
    expect(chip).toHaveAttribute('tabindex', '0')
    expect(chip.dataset.tip).toMatch(/^Put on reserve by Recruiter · .+\. Note: No AWS yet$/)
    expect(screen.getByRole('button', { name: 'Take off reserve' })).toBeInTheDocument()
  })

  it('offers the hiring manager no proposal', async () => {
    await setup('en', [RANKED], '/candidate/C-1001', () => {}, 'manager')
    await screen.findByRole('heading', { level: 1, name: 'C-1001' })
    expect(screen.queryByRole('link', { name: 'Propose an interview' })).not.toBeInTheDocument()
    expect(screen.getByText(/This step is the recruiter/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Put on reserve' })).toBeInTheDocument()
  })

  it('shows a refused note and keeps the window open', async () => {
    const { api, user } = await setup('en', [RANKED], '/candidate/C-1001', (made) => {
      made.reserveFails = true
    })
    await user.click(await screen.findByRole('button', { name: 'Put on reserve' }))
    const dialog = screen.getByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: 'Put them on reserve' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(/identity/)
    expect(api.reserves).toEqual([])
  })

  it('takes the candidate off reserve without a question', async () => {
    const { user } = await setup('en', [{ ...RANKED, reserve: { ...RESERVE } }])
    expect(await screen.findByText('On reserve')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Take off reserve' }))
    await waitFor(() => expect(screen.queryByText('On reserve')).not.toBeInTheDocument())
    expect(screen.getByRole('button', { name: 'Put on reserve' })).toBeInTheDocument()
  })

  it('keeps the view of the list on the way back', async () => {
    await setup('en', [RANKED], '/candidate/C-1001?view=reserve')
    await screen.findByRole('heading', { level: 1, name: 'C-1001' })
    expect(screen.getByRole('link', { name: /Back to the shortlist/ })).toHaveAttribute(
      'href',
      '/shortlist?view=reserve',
    )
  })

  it('is written in Turkish too', async () => {
    await setup('tr', [{ ...NONE_REQUIRED, reserve: { ...RESERVE } }])
    const chip = await screen.findByText('Yedekte')
    expect(chip.dataset.tip).toMatch(/^Ayşe yedeğe aldı · .+\. Not: No AWS; look again later\.$/)
    expect(screen.getByRole('button', { name: 'Yedekten çıkarın' })).toBeInTheDocument()
    // Set aside, proposing stays plain for one who meets no required one.
    expect(screen.getByRole('link', { name: 'Görüşme önerin' })).toHaveClass('ghost')
    expect(screen.getByText(/zorunlu gereksinimlerin hiçbirini karşılamıyor/)).toBeInTheDocument()
  })
})

describe('a met that rests on a list of skills', () => {
  // Expectations written before the chip was built: a met the server marks
  // as list-only keeps its status and gets a chip beside it whose tip
  // says where to look; nothing else is marked.
  const LISTED: RankedCandidate = {
    ...RANKED,
    judgements: [
      { ...item('Python', 'required', 'met', 'Python and PostgreSQL'), list_only: true },
      item('FastAPI', 'required', 'met', 'three services with FastAPI'),
      { ...item('Docker', 'preferred', 'partial', 'Backend developer, 5 years'), list_only: true },
      item('AWS', 'preferred', 'unknown'),
      item('Leadership', 'preferred', 'not_met', 'Trained ranking models'),
    ],
  }
  const row = (skill: string) =>
    screen.getByRole('button', { name: new RegExp(`^${skill}`) }).closest('li') as HTMLElement

  it('marks the listed met and keeps its status', async () => {
    await setup('en', [LISTED])
    await screen.findByRole('heading', { level: 1, name: 'C-1001' })
    expect(within(row('Python')).getByText('List only')).toHaveClass('chip', 'warn')
    expect(within(row('Python')).getByText('Meets')).toBeInTheDocument()
    expect(within(row('FastAPI')).queryByText('List only')).not.toBeInTheDocument()
    // Only a met is marked: a partial the server flagged by mistake is not.
    expect(within(row('Docker')).queryByText('List only')).not.toBeInTheDocument()
    expect(screen.getAllByText('List only')).toHaveLength(1)
  })

  it('explains the chip in its tip', async () => {
    await setup('tr', [LISTED])
    await screen.findByRole('heading', { level: 1, name: 'C-1001' })
    expect(screen.queryByText(/Kanıt yalnızca bir beceri listesinde/)).not.toBeInTheDocument()
    const chip = within(row('Python')).getByText('Yalnız listede')
    expect(chip).toHaveAttribute('tabindex', '0')
    expect(chip.dataset.tip).toMatch(/^Kanıt yalnızca bir beceri listesinde geçiyor/)
  })

  it('explains the blind chip in its tip', async () => {
    await setup('en', [LISTED])
    await screen.findByRole('heading', { level: 1, name: 'C-1001' })
    expect(screen.getByText('Identity hidden · blind evaluation').dataset.tip).toMatch(
      /never reach the model/,
    )
  })

  it('reads the status inside the row button', async () => {
    await setup('en', [LISTED])
    await screen.findByRole('heading', { level: 1, name: 'C-1001' })
    expect(screen.getByRole('button', { name: /^Python\s*· required · Meets/ })).toBeInTheDocument()
  })
})
