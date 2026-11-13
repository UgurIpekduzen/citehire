import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'
import type { Judgement, RankedCandidate, Ranking } from '../api/client'
import { FakeApi, renderWithProviders } from '../test/render'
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
  }: { approved?: boolean; posting?: string | null; lang?: 'tr' | 'en' } = {},
) {
  const api = new FakeApi()
  api.ranking = ranking
  const made = await api.uploadPosting('text')
  if (approved) {
    await api.confirmRequirements(
      made.posting_id,
      made.requirements.map((r) => ({ ...r })),
    )
  }
  renderWithProviders(<Shortlist api={api} />, { posting, lang })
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

  it('warns where a required requirement is not met and shows a partial quote', async () => {
    await setup([candidate(1, 0.31, WEAK)])
    expect(await screen.findByText('Required 0/2')).toHaveClass('warn')
    expect(screen.getByText('2 unclear')).toBeInTheDocument()
    expect(screen.getByText('No evidence was found for any requirement.')).toBeInTheDocument()
    expect(screen.getByText('“some Python scripts” · Python')).toBeInTheDocument()
  })

  it('shows the top five and the rest on request', async () => {
    const many = Array.from({ length: 8 }, (_, i) => candidate(i + 1, 0.9 - i * 0.1, GOOD))
    const { user } = await setup(many)
    await screen.findByText(`Top ${TOP} candidates`)
    expect(screen.getAllByText(/^C-100\d$/)).toHaveLength(TOP)
    await user.click(screen.getByRole('button', { name: 'Show all (8)' }))
    expect(screen.getAllByText(/^C-100\d$/)).toHaveLength(8)
    await user.click(screen.getByRole('button', { name: 'Show only the top 5 candidates' }))
    expect(screen.getAllByText(/^C-100\d$/)).toHaveLength(TOP)
  })

  it('explains how the result was found, from the data', async () => {
    await setup([candidate(1, 0.86, GOOD), candidate(2, 0.31, WEAK)])
    expect(await screen.findByText('Scan · 2 candidates in the pool')).toBeInTheDocument()
    expect(screen.getByText('Scoring · 2 candidates scored against 3 requirements')).toBeInTheDocument()
    // Three claims (two met, one partial), each with a quote.
    expect(screen.getByText('Evidence · 3 of 3 claims come with a quote from the CV')).toBeInTheDocument()
    expect(screen.getByText('A required requirement weighs 2, a preferred one 1.')).toBeInTheDocument()
  })

  it('links each candidate to the card', async () => {
    await setup([candidate(1, 0.86, GOOD)])
    const link = await screen.findByRole('link', { name: 'Open the card of C-1001' })
    expect(link).toHaveAttribute('href', '/candidate/C-1001')
  })

  it('says so when the requirements were not approved', async () => {
    await setup([candidate(1, 0.86, GOOD)], { approved: false })
    expect(await screen.findByText('The requirements are not approved yet')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to the job' })).toHaveAttribute('href', '/job')
  })

  it('sends a visitor with no job to the job screen', async () => {
    await setup([], { posting: null })
    expect(screen.getByText('No job chosen yet')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Go to the job' })).toHaveAttribute('href', '/job')
  })

  it('says the pool is empty', async () => {
    await setup([])
    expect(await screen.findByText('The pool is empty. Add CVs first.')).toBeInTheDocument()
  })

  it('tells that the evaluation can take a while while it runs', async () => {
    const api = new FakeApi()
    await api.uploadPosting('text')
    renderWithProviders(<Shortlist api={api} />, { posting: 'P-1' })
    expect(screen.getByText(/this can take about a minute/)).toBeInTheDocument()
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
    expect(screen.getByText('Bunu nasıl bulduk?')).toBeInTheDocument()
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
