import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router'
import {
  ApiError,
  type Answer,
  type Api,
  type Card,
  type CvContent,
  type CvSummary,
  type Posting,
  type PostingSummary,
  type Ranking,
  type RequirementInput,
} from '../api/client'
import { I18nProvider } from '../i18n/I18nProvider'
import type { Lang } from '../i18n/lang'
import { PostingProvider } from '../posting/PostingProvider'
import { ThemeProvider } from '../theme/ThemeProvider'

export function renderWithProviders(
  ui: ReactElement,
  {
    lang = 'en',
    route = '/',
    posting = null,
  }: { lang?: Lang; route?: string; posting?: string | null } = {},
) {
  return render(
    <ThemeProvider>
      <I18nProvider initial={lang}>
        <PostingProvider initial={posting}>
          <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
        </PostingProvider>
      </I18nProvider>
    </ThemeProvider>,
  )
}

// An API in memory that does what the real one does to a CV: it takes the
// identity lines out and answers with a pseudonym.
export class FakeApi implements Api {
  readonly uploads: string[] = []
  readonly postingUploads: string[] = []
  readonly confirmed: RequirementInput[][] = []
  // What the fake "model" finds in a posting, and what it leaves out.
  extracted: Posting['requirements'] = [
    { skill: 'Python', importance: 'required', min_years: 3, quote: 'Python, 3 years' },
    { skill: 'SQL', importance: 'required', min_years: null, quote: 'SQL' },
    { skill: 'Docker', importance: 'preferred', min_years: null, quote: 'Docker' },
  ]
  excluded: Posting['excluded'] = []
  dropped: Posting['dropped'] = []
  ranking: Ranking['candidates'] = []
  readonly questions: string[] = []
  // What the fake agent answers to a question.
  answer: Pick<Answer, 'answer' | 'evidence' | 'reason'> = {
    answer: 'unknown',
    evidence: '',
    reason: null,
  }
  askFails = false
  private readonly postings = new Map<string, Posting>()
  failFrom: number | null = null
  unreachable = false
  private readonly cvs = new Map<string, string>()

  private check() {
    if (this.unreachable) throw new ApiError(0, 'network')
  }

  async listPostings(): Promise<PostingSummary[]> {
    this.check()
    return [...this.postings.values()].map((p) => ({
      posting_id: p.posting_id,
      title: p.title,
      requirements: p.requirements.length,
      approved: p.approved,
    }))
  }

  async readPosting(id: string): Promise<Posting> {
    this.check()
    const found = this.postings.get(id)
    if (found === undefined) throw new ApiError(404, 'no posting with this id')
    return found
  }

  async uploadPosting(text: string): Promise<Posting> {
    this.check()
    this.postingUploads.push(text)
    const posting: Posting = {
      posting_id: `P-${this.postings.size + 1}`,
      title: 'Backend Engineer',
      text,
      requirements: this.extracted,
      excluded: this.excluded,
      dropped: this.dropped,
      approved: false,
      weights: { required: 2, preferred: 1, similarity: 0 },
    }
    this.postings.set(posting.posting_id, posting)
    return posting
  }

  async confirmRequirements(id: string, items: RequirementInput[]): Promise<Posting> {
    this.check()
    this.confirmed.push(items)
    const found = await this.readPosting(id)
    const refused = items.find((i) => /\bmale\b/i.test(i.skill))
    if (refused) {
      throw new ApiError(422, `'${refused.skill}' touches a protected attribute (gender)`)
    }
    const next: Posting = {
      ...found,
      approved: true,
      requirements: items.map((i) => ({
        skill: i.skill,
        importance: i.importance,
        min_years: i.min_years,
        quote: i.quote ?? i.skill,
      })),
    }
    this.postings.set(id, next)
    return next
  }

  async readRanking(id: string): Promise<Ranking> {
    this.check()
    await this.readPosting(id)
    return { posting_id: id, candidates: this.ranking }
  }

  async readCard(id: string, pseudonym: string): Promise<Card> {
    this.check()
    await this.readPosting(id)
    const found = this.ranking.find((c) => c.pseudonym === pseudonym)
    if (found === undefined) throw new ApiError(404, 'no CV with this pseudonym')
    const count = (status: string) => found.judgements.filter((j) => j.status === status).length
    return {
      posting_id: id,
      title: 'Backend Engineer',
      pseudonym,
      rank: found.rank,
      pool_size: this.ranking.length,
      score: found.score,
      coverage: found.coverage,
      similarity: found.similarity,
      counts: {
        met: count('met'),
        partial: count('partial'),
        not_met: count('not_met'),
        unknown: count('unknown'),
      },
      items: found.judgements,
    }
  }

  async askQuestion(_id: string, pseudonym: string, question: string): Promise<Answer> {
    this.check()
    this.questions.push(question)
    if (this.askFails) throw new ApiError(503, 'the model server did not answer')
    return { pseudonym, question, ...this.answer }
  }

  async listCvs(): Promise<CvSummary[]> {
    this.check()
    return [...this.cvs].map(([pseudonym, content]) => ({
      pseudonym,
      characters: content.length,
    }))
  }

  async readCv(pseudonym: string): Promise<CvContent> {
    this.check()
    const content = this.cvs.get(pseudonym)
    if (content === undefined) throw new ApiError(404, 'no CV with this pseudonym')
    return { pseudonym, content }
  }

  async uploadCv(text: string): Promise<{ pseudonym: string }> {
    this.check()
    this.uploads.push(text)
    if (this.failFrom !== null && this.uploads.length >= this.failFrom) {
      throw new ApiError(413, 'the text is too long')
    }
    const pseudonym = `C-${String(1000 + this.cvs.size)}`
    const content = text
      .replace(/[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g, '[EMAIL]')
      .replace(/\+\d[\d ]{8,}/g, '[PHONE]')
      .replace(/^[^\n]*\n/, '[NAME]\n')
    this.cvs.set(pseudonym, content)
    return { pseudonym }
  }
}
