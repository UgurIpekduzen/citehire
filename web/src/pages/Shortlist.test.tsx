import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'
import type { Judgement, RankedCandidate, Ranking } from '../api/client'
import { FakeApi, renderWithProviders, findByTip } from '../test/render'
import { Shortlist, TOP } from './Shortlist'

function judgement(
  skill: string,
  importance: Judgement['importance'],
  status: Judgement['status'],
  quote = '',
): Judgement {
  return { skill, importance, status, quote, note: '' }
}

function candidate(rank: number, score: number, judgements: Judgement[]): RankedCandidate {
  return {
    rank,
    pseudonym: `C-${1000 + rank}`,
    score,
    coverage: score,
    similarity: 0,
    applied: false,
    judgements,
  }
}

const GOOD = [
  judgement('Python', 'required', 'met', 'Python for 5 years'),
  judgement('SQL', 'required', 'met', 'SQL daily'),
  judgement('Docker', 'preferred', 'unknown'),
]
const WEAK = [
  judgement('Python', 'required', 'partial', 'some Python scripts'),
  judgement('SQL', 'required', 'unknown'),
  judgement('Docker', 'preferred', 'unknown'),
]

async function setup(
  ranking: RankedCandidate[],
  {
    approved = true,
    posting = 'P-1',
    lang = 'en',
    route = '/',
    similarity = 0,
  }: {
    approved?: boolean
    posting?: string | null
    lang?: 'tr' | 'en'
    route?: string
    similarity?: number
  } = {},
) {
  const api = new FakeApi()
  api.ranking = ranking
  const made = await api.uploadPosting('text')
  made.weights.similarity = similarity
  if (approved) {
    await api.confirmRequirements(
      made.posting_id,
      made.requirements.map((r) => ({ ...r })),
    )
  }
  renderWithProviders(<Shortlist api={api} />, { posting, lang, route })
  return { api, user: userEvent.setup() }
}

describe('the shortlist screen', () => {
  it('lists the candidates in the order the API gave, with score and quote', async () => {
    await setup([candidate(1, 0.86, GOOD), candidate(2, 0.31, WEAK)])
    const items = await screen.findAllByRole('listitem')
    const first = items.find((i) => within(i).queryByText('C-1001')) as HTMLElement
    expect(within(first).getByRole('img', { name: 'Score 86' })).toBeInTheDocument()
    expect(within(first).getByText('Required 2/2')).toBeInTheDocument()
    expect(within(first).getByText('1 unclear')).toBeInTheDocument()
    expect(within(first).getByText('Met: Python, SQL')).toBeInTheDocument()
    expect(within(first).getByText('“Python for 5 years” · Python')).toBeInTheDocument()
    const order = screen.getAllByText(/^C-100\d$/).map((e) => e.textContent)
    expect(order).toEqual(['C-1001', 'C-1002'])
  })

  it('names the partly met requirements and their quote', async () => {
    await setup([candidate(1, 0.31, WEAK)])
    expect(await screen.findByText('Required 0/2')).toHaveClass('warn')
    expect(screen.getByText('2 unclear')).toBeInTheDocument()
    expect(screen.getByText('Partly met: Python')).toBeInTheDocument()
    expect(screen.queryByText(/No evidence was found/)).not.toBeInTheDocument()
    expect(screen.getByText('“some Python scripts” · Python')).toBeInTheDocument()
  })

  it('says no evidence was found when nothing is met', async () => {
    await setup([candidate(1, 0, [judgement('Python', 'required', 'unknown')])])
    expect(await screen.findByText('No evidence was found for any requirement.')).toBeInTheDocument()
  })

  it('keeps a long quote to two lines with the whole in its title', async () => {
    const long = 'Built services. '.repeat(30).trim()
    await setup([candidate(1, 0.5, [judgement('Python', 'required', 'met', long)])])
    const line = await findByTip(long)
    expect(line).toHaveClass('quote-line')
  })

  it('shows the first line of a joined quote', async () => {
    const joined = 'Builds Python services. - Works with Postgres daily.'
    await setup([candidate(1, 0.5, [judgement('Python', 'required', 'met', joined)])])
    const line = await findByTip(joined)
    expect(line).toHaveTextContent('Builds Python services. …')
    expect(line).not.toHaveTextContent('Postgres')
  })

  it('explains the count chips in their tips', async () => {
    await setup([
      candidate(1, 0.5, [
        judgement('Python', 'required', 'met', 'Wrote Python.'),
        judgement('SQL', 'required', 'unknown'),
      ]),
    ])
    const met = await screen.findByText('Required 1/2')
    expect(met.dataset.tip).toBe('1 of the 2 required requirements are met.')
    expect(met).toHaveAttribute('tabindex', '0')
    expect(screen.getByText('1 unclear').dataset.tip).toMatch(/^No evidence was found/)
  })

  it('marks a CV that repeats another', async () => {
    await setup([
      candidate(1, 0.86, GOOD),
      { ...candidate(2, 0.86, GOOD), duplicate_of: 'C-1001' },
    ])
    // The top counts people: the repeat shows in the whole list.
    await userEvent.click(await screen.findByRole('button', { name: 'Show all (2)' }))
    const chip = await screen.findByText('Nearly the same CV as C-1001')
    expect(chip).toHaveClass('chip', 'warn')
    expect(chip).toHaveAttribute('data-tip', expect.stringContaining('nearly the same'))
    expect(screen.getAllByText(/^Nearly the same CV as/)).toHaveLength(1)
  })

  it('shows the top five and the rest on request', async () => {
    const many = Array.from({ length: 8 }, (_, i) => candidate(i + 1, 0.9 - i * 0.1, GOOD))
    const { user } = await setup(many)
    await screen.findByText(`Top ${TOP} Candidates`)
    expect(screen.getAllByText(/^C-100\d$/)).toHaveLength(TOP)
    await user.click(screen.getByRole('button', { name: 'Show all (8)' }))
    expect(screen.getAllByText(/^C-100\d$/)).toHaveLength(8)
    // The heading says the whole list is shown, not the top five.
    expect(screen.getByRole('heading', { level: 1, name: 'All Candidates' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Show only the top 5 candidates' }))
    expect(screen.getAllByText(/^C-100\d$/)).toHaveLength(TOP)
    expect(screen.getByRole('heading', { level: 1, name: `Top ${TOP} Candidates` })).toBeInTheDocument()
  })

  it('counts people in the top, not repeated CVs', async () => {
    const many = Array.from({ length: 6 }, (_, i) => candidate(i + 1, 0.9 - i * 0.1, GOOD))
    many[1] = { ...many[1], duplicate_of: 'C-1001' }
    const { user } = await setup(many)
    await screen.findByText(`Top ${TOP} Candidates`)
    expect(screen.getAllByText(/^C-100\d$/).map((e) => e.textContent)).toEqual([
      'C-1001',
      'C-1003',
      'C-1004',
      'C-1005',
      'C-1006',
    ])
    await user.click(screen.getByRole('button', { name: 'Show all (6)' }))
    expect(screen.getAllByText(/^C-100\d$/)[1]).toHaveTextContent('C-1002')
  })

  it('says the data stayed on the computer', async () => {
    await setup([candidate(1, 0.86, GOOD)])
    expect(await screen.findByText(/Candidate data did not leave your computer\./)).toHaveClass('lead')
    expect(screen.queryByText('Method')).not.toBeInTheDocument()
  })

  it('explains the score when the mouse is over the (i)', async () => {
    const { user } = await setup([candidate(1, 0.86, GOOD)])
    const button = await screen.findByRole('button', {
      name: 'Explanation: How is the score calculated?',
    })
    await user.hover(button)
    const note = screen.getByRole('note')
    expect(within(note).getByText('How is the score calculated?')).toHaveClass('info-title')
    expect(within(note).getAllByRole('listitem').map((i) => i.textContent)).toEqual([
      'A requirement met counts whole, one partly met counts half.',
      'A requirement not met or unknown counts nothing.',
      'A required requirement weighs 2, a preferred one 1.',
      'The same judgements always give the same order.',
    ])
    await user.unhover(button)
    expect(screen.queryByRole('note')).not.toBeInTheDocument()
  })

  it('keeps the score note open after a click', async () => {
    const { user } = await setup([candidate(1, 0.86, GOOD)])
    const button = await screen.findByRole('button', {
      name: 'Explanation: How is the score calculated?',
    })
    await user.click(button)
    await user.unhover(button)
    expect(screen.getByRole('note')).toBeInTheDocument()
    expect(button).toHaveAttribute('aria-expanded', 'true')
    await user.click(button)
    expect(screen.queryByRole('note')).not.toBeInTheDocument()
  })

  it('names the share of the similarity when it counts', async () => {
    const { user } = await setup([candidate(1, 0.86, GOOD)], { similarity: 0.25 })
    await user.click(
      await screen.findByRole('button', { name: 'Explanation: How is the score calculated?' }),
    )
    expect(
      screen.getByText('25% of the score comes from the text similarity.'),
    ).toBeInTheDocument()
  })

  it('warns only when a claim has no quote', async () => {
    const odd = [judgement('Python', 'required', 'met', '')]
    await setup([candidate(1, 0.86, GOOD), candidate(2, 0.5, odd)])
    expect(await screen.findByText(/Claims with no quote from the CV: 1\./)).toHaveClass(
      'notice',
      'warn',
    )
  })

  it('shows no quote warning when every claim has one', async () => {
    await setup([candidate(1, 0.86, GOOD), candidate(2, 0.31, WEAK)])
    await screen.findByText('C-1001')
    expect(screen.queryByText(/no quote from the CV/)).not.toBeInTheDocument()
  })

  it('warns on a candidate whose CV was read in part', async () => {
    await setup([{ ...candidate(1, 0.86, GOOD), partly_read: true }, candidate(2, 0.31, WEAK)])
    expect(await screen.findAllByText('Read in part')).toHaveLength(1)
  })

  it('warns on a candidate with dates apart from jobs', async () => {
    await setup([{ ...candidate(1, 0.86, GOOD), dates_apart: true }, candidate(2, 0.31, WEAK)])
    expect(await screen.findAllByText('Dates apart')).toHaveLength(1)
  })

  it('marks a candidate whose years need a check', async () => {
    const apart = {
      ...GOOD[0],
      skill: '.NET',
      note: 'the years are stated apart from the thing: 11 of 15 years are shown with it',
    }
    await setup([candidate(1, 0.86, [apart]), candidate(2, 0.31, WEAK)])
    expect(await screen.findAllByText(/^Check the years/)).toHaveLength(1)
    expect(screen.getByText('Check the years: .NET')).toBeInTheDocument()
  })

  it('says when a person has checked the years', async () => {
    const answered = {
      ...GOOD[0],
      note: 'the years are stated apart from the thing: 11 of 15 years are shown with it; a person confirmed the years',
    }
    await setup([candidate(1, 0.86, [answered])])
    expect(await screen.findByText('Years decided')).toBeInTheDocument()
    expect(screen.queryByText(/^Check the years/)).not.toBeInTheDocument()
  })

  it('links each candidate to the card', async () => {
    await setup([candidate(1, 0.86, GOOD)])
    const link = await screen.findByRole('link', { name: 'Open the card of C-1001' })
    expect(link).toHaveAttribute('href', '/candidate/C-1001')
  })

  it('says so when the requirements were not approved', async () => {
    await setup([candidate(1, 0.86, GOOD)], { approved: false })
    expect(await screen.findByText('The requirements are not approved yet')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to the job' })).toHaveAttribute('href', '/')
  })

  it('sends a visitor with no job to the job screen', async () => {
    await setup([], { posting: null })
    expect(screen.getByText('No Job Selected')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Go to the job' })).toHaveAttribute('href', '/')
  })

  it('says the pool is empty', async () => {
    await setup([])
    expect(await screen.findByText('The pool is empty. Add CVs first.')).toBeInTheDocument()
  })

  it('tells that the evaluation can take a while while it runs', async () => {
    const api = new FakeApi()
    await api.uploadPosting('text')
    renderWithProviders(<Shortlist api={api} />, { posting: 'P-1' })
    expect(screen.getByText(/which can take about a minute/)).toBeInTheDocument()
    expect(await screen.findByText('The pool is empty. Add CVs first.')).toBeInTheDocument()
  })

  it('reports an error of the API', async () => {
    const api = new FakeApi()
    renderWithProviders(<Shortlist api={api} />, { posting: 'P-404' })
    expect(await screen.findByText(/There is no posting with this id/)).toBeInTheDocument()
  })

  it('is written in Turkish too', async () => {
    await setup([candidate(1, 0.86, GOOD)], { lang: 'tr' })
    expect(await screen.findByText('Zorunlu 2/2')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Skor 86' })).toBeInTheDocument()
    expect(screen.getByText('Karşılanan: Python, SQL')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'C-1001 kartını açın' })).toBeInTheDocument()
    expect(screen.getByText(/Aday verileri bilgisayarınızdan çıkmadı\./)).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Açıklama: Skor nasıl hesaplanır?' }),
    ).toBeInTheDocument()
  })
})

// A fake API whose ranking can be held back, to look at the screen while a
// new read is on its way.
class HeldApi extends FakeApi {
  gate: Promise<void> | null = null

  async readRanking(id: string): Promise<Ranking> {
    if (this.gate) await this.gate
    return super.readRanking(id)
  }
}

// The shortlist, shown and hidden: coming back to the screen is a new visit.
function Visits({ api }: { api: HeldApi }) {
  const [open, setOpen] = useState(true)
  return (
    <>
      <button type="button" onClick={() => setOpen((now) => !now)}>
        switch
      </button>
      {open && <Shortlist api={api} />}
    </>
  )
}

async function visited() {
  const api = new HeldApi()
  api.ranking = [candidate(1, 0.9, GOOD)]
  const made = await api.uploadPosting('text')
  await api.confirmRequirements(made.posting_id, made.requirements.map((r) => ({ ...r })))
  renderWithProviders(<Visits api={api} />, { posting: made.posting_id })
  const user = userEvent.setup()
  expect(await screen.findByText('C-1001')).toBeInTheDocument()
  return { api, user }
}

describe('coming back to the shortlist', () => {
  it('shows the earlier scan at once and replaces it when the new read arrives', async () => {
    const { api, user } = await visited()
    await user.click(screen.getByRole('button', { name: 'switch' }))
    expect(screen.queryByText('C-1001')).not.toBeInTheDocument()

    let release: () => void = () => undefined
    api.gate = new Promise<void>((resolve) => {
      release = resolve
    })
    api.ranking = [candidate(1, 0.9, GOOD), candidate(2, 0.5, WEAK)]
    await user.click(screen.getByRole('button', { name: 'switch' }))

    // Before the new read has answered: the earlier result, and a note.
    expect(screen.getByText('C-1001')).toBeInTheDocument()
    expect(screen.queryByText('C-1002')).not.toBeInTheDocument()
    expect(screen.getByText(/Showing the results of the earlier scan, updating/)).toBeInTheDocument()
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument()

    release()
    expect(await screen.findByText('C-1002')).toBeInTheDocument()
    expect(screen.queryByText(/Showing the results of the earlier scan/)).not.toBeInTheDocument()
  })

  it('keeps the earlier scan on screen when the new read fails, and says so', async () => {
    const { api, user } = await visited()
    await user.click(screen.getByRole('button', { name: 'switch' }))
    api.unreachable = true
    await user.click(screen.getByRole('button', { name: 'switch' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/could not be refreshed/)
    expect(screen.getByText('C-1001')).toBeInTheDocument()
  })

  it('has nothing to show for a posting that was not read before', async () => {
    const api = new HeldApi()
    api.ranking = [candidate(1, 0.9, GOOD)]
    const made = await api.uploadPosting('text')
    let release: () => void = () => undefined
    api.gate = new Promise<void>((resolve) => {
      release = resolve
    })
    renderWithProviders(<Visits api={api} />, { posting: made.posting_id })
    expect(screen.queryByText('C-1001')).not.toBeInTheDocument()
    expect(screen.queryByText(/Showing the results of the earlier scan/)).not.toBeInTheDocument()
    release()
    await waitFor(() => expect(screen.getByText('C-1001')).toBeInTheDocument())
  })
})

describe('the shortlist cut to the applicants', () => {
  const applied = { ...candidate(2, 0.5, GOOD), applied: true }
  const pool = [candidate(1, 0.86, GOOD), applied, candidate(3, 0.2, WEAK)]

  it('marks the people who applied and offers the cut', async () => {
    await setup(pool)
    expect(await screen.findByRole('button', { name: 'All CVs (3)' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    expect(screen.getByRole('button', { name: 'Applicants (1)' })).toHaveAttribute(
      'aria-pressed',
      'false',
    )
    const row = screen.getAllByRole('listitem').find((i) => within(i).queryByText('C-1002'))
    expect(within(row as HTMLElement).getByText('Applied')).toBeInTheDocument()
    expect(screen.getAllByText('Applied')).toHaveLength(1)
  })

  it('shows only the applicants when the cut is chosen', async () => {
    const { user } = await setup(pool)
    await user.click(await screen.findByRole('button', { name: 'Applicants (1)' }))
    expect(screen.getAllByText(/^C-100\d$/).map((e) => e.textContent)).toEqual(['C-1002'])
    await user.click(screen.getByRole('button', { name: 'All CVs (3)' }))
    expect(screen.getAllByText(/^C-100\d$/)).toHaveLength(3)
  })

  it('opens from the address and hands the cut to the card links', async () => {
    await setup(pool, { route: '/shortlist?scope=applicants' })
    const link = await screen.findByRole('link', { name: /C-1002/ })
    expect(link).toHaveAttribute('href', '/candidate/C-1002?scope=applicants')
    expect(screen.queryByText('C-1001')).not.toBeInTheDocument()
  })

  it('still says the whole pool was read when the list is cut', async () => {
    const { user } = await setup(pool)
    await user.click(await screen.findByRole('button', { name: 'Applicants (1)' }))
    expect(
      screen.getByText(/Showing the 1 applicants among the 3 CVs in the pool/),
    ).toBeInTheDocument()
  })

  it('offers no cut when nobody applied', async () => {
    await setup([candidate(1, 0.86, GOOD)])
    await screen.findByText('C-1001')
    expect(screen.queryByRole('button', { name: /Applicants/ })).not.toBeInTheDocument()
    expect(screen.queryByText('Applied')).not.toBeInTheDocument()
  })

  it('writes the cut in Turkish', async () => {
    await setup(pool, { lang: 'tr' })
    expect(await screen.findByRole('button', { name: 'Başvuranlar (1)' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Tüm CV’ler (3)' })).toBeInTheDocument()
    expect(screen.getByText('Başvurdu')).toBeInTheDocument()
  })
})

// Six candidates, the third and the sixth on reserve.
function withReserves(): RankedCandidate[] {
  const list = [0.9, 0.8, 0.7, 0.6, 0.5, 0.4].map((score, at) => candidate(at + 1, score, GOOD))
  for (const at of [2, 5])
    list[at].reserve = { reserved_by: 'Ayşe', reserved_at: '2026-12-03T11:20:00Z', note: '' }
  return list
}

// The pseudonyms of the rows shown, in order.
async function rows() {
  return (await screen.findAllByRole('listitem'))
    .filter((row) => row.classList.contains('candidate'))
    .map((row) => row.querySelector('.mono')?.textContent)
}

describe('the reserve on the shortlist', () => {
  it('leaves the reserves out of the shortlist', async () => {
    await setup(withReserves())
    const group = await screen.findByRole('group', { name: 'Which candidates to show' })
    const names = within(group).getAllByRole('button').map((b) => b.textContent)
    expect(names).toEqual(['All (6)', 'Shortlist (4)', 'On reserve (2)'])
    expect(within(group).getByRole('button', { name: 'Shortlist (4)' })).toHaveAttribute('aria-pressed', 'true')
    expect(await rows()).toEqual(['C-1001', 'C-1002', 'C-1004', 'C-1005'])
    expect(screen.queryByText('On reserve')).not.toBeInTheDocument()
  })

  it('shows only the reserves in score order', async () => {
    const { user } = await setup(withReserves())
    await user.click(await screen.findByRole('button', { name: 'On reserve (2)' }))
    expect(screen.getByRole('heading', { level: 1, name: 'Reserves' })).toBeInTheDocument()
    expect(await rows()).toEqual(['C-1003', 'C-1006'])
    expect(screen.getByText(/shown in score order/)).toBeInTheDocument()
  })

  it('shows every candidate with a reserve chip', async () => {
    const { user } = await setup(withReserves())
    await user.click(await screen.findByRole('button', { name: 'All (6)' }))
    expect(screen.getByRole('heading', { level: 1, name: 'All Candidates' })).toBeInTheDocument()
    expect(await rows()).toEqual(['C-1001', 'C-1002', 'C-1003', 'C-1004', 'C-1005', 'C-1006'])
    expect(screen.getAllByText('On reserve')).toHaveLength(2)
    // A list asked for whole is not cut to the top.
    expect(screen.queryByRole('button', { name: /Show all/ })).not.toBeInTheDocument()
  })

  it('keeps the view on the link to the card', async () => {
    await setup(withReserves(), { route: '/?view=reserve' })
    const link = await screen.findByRole('link', { name: /C-1003/ })
    expect(link).toHaveAttribute('href', '/candidate/C-1003?view=reserve')
  })

  it('cuts the view to the applicants too', async () => {
    const list = withReserves()
    list[2].applied = true
    list[0].applied = true
    const { user } = await setup(list, { route: '/?scope=applicants' })
    const group = await screen.findByRole('group', { name: 'Which candidates to show' })
    expect(within(group).getByRole('button', { name: 'On reserve (1)' })).toBeInTheDocument()
    await user.click(within(group).getByRole('button', { name: 'On reserve (1)' }))
    expect(await rows()).toEqual(['C-1003'])
  })

  it('offers no view while no one is on reserve', async () => {
    await setup([candidate(1, 0.86, GOOD)])
    await screen.findAllByRole('listitem')
    expect(screen.queryByRole('group', { name: 'Which candidates to show' })).not.toBeInTheDocument()
  })

  it('is written in Turkish too', async () => {
    await setup(withReserves(), { lang: 'tr', route: '/?view=all' })
    const group = await screen.findByRole('group', { name: 'Hangi adaylar gösterilsin' })
    const names = within(group).getAllByRole('button').map((b) => b.textContent)
    expect(names).toEqual(['Hepsi (6)', 'Kısa liste (4)', 'Yedekte (2)'])
    expect(screen.getAllByText('Yedekte')).toHaveLength(2)
  })
})
