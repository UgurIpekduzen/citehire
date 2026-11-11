import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router'
import { ApiError, type Api, type CvContent, type CvSummary } from '../api/client'
import { I18nProvider } from '../i18n/I18nProvider'
import type { Lang } from '../i18n/lang'
import { ThemeProvider } from '../theme/ThemeProvider'

export function renderWithProviders(
  ui: ReactElement,
  { lang = 'en', route = '/' }: { lang?: Lang; route?: string } = {},
) {
  return render(
    <ThemeProvider>
      <I18nProvider initial={lang}>
        <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
      </I18nProvider>
    </ThemeProvider>,
  )
}

// An API in memory that does what the real one does to a CV: it takes the
// identity lines out and answers with a pseudonym.
export class FakeApi implements Api {
  readonly uploads: string[] = []
  failFrom: number | null = null
  unreachable = false
  private readonly cvs = new Map<string, string>()

  private check() {
    if (this.unreachable) throw new ApiError(0, 'network')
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
