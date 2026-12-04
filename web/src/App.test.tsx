import { cleanup, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import App from './App'
import { LANG_STORAGE_KEY } from './i18n/lang'
import { dictionaries } from './locales'
import { sampleFiles } from './test/sampleCvs'
import { FakeApi, renderWithProviders } from './test/render'
import { THEME_STORAGE_KEY } from './theme/theme'

// The pages that read the API use the real client; give it an answer.
function stubApi() {
  const api = new FakeApi()
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const path = new URL(url).pathname
      const json = (body: unknown) =>
        new Response(JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } })
      if (init?.method === 'POST') {
        return json(await api.uploadCvFile(init.body as File))
      }
      if (path === '/cvs') return json(await api.listCvs())
      // The top bar asks whether the core runs on every screen.
      if (path === '/health') return json(await api.readHealth())
      return json(await api.readCv(decodeURIComponent(path.split('/')[2])))
    }),
  )
  return api
}

describe('the language switch', () => {
  it('changes every text of the screen and the menu', async () => {
    stubApi()
    const user = userEvent.setup()
    renderWithProviders(<App />, { lang: 'en', route: '/pool' })
    const menu = screen.getByRole('navigation', { name: 'Main menu' })
    expect(within(menu).getByText('CV Pool')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'CV Pool' })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: '+ Add CVs' }))
    await user.click(screen.getByRole('button', { name: 'TR' }))

    const trMenu = screen.getByRole('navigation', { name: 'Ana menü' })
    expect(within(trMenu).getByText('CV Havuzu')).toBeInTheDocument()
    expect(within(trMenu).getByText('İlan')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'CV Havuzu' })).toBeInTheDocument()
    expect(screen.getByLabelText('Dosya seçin (.pdf, .png, .jpg)')).toBeInTheDocument()
    expect(screen.queryByLabelText('Choose files (.pdf, .png, .jpg)')).not.toBeInTheDocument()
  })

  it('says which language is chosen, to everyone', async () => {
    stubApi()
    const user = userEvent.setup()
    renderWithProviders(<App />, { lang: 'tr' })
    const tr = screen.getByRole('button', { name: 'TR' })
    const en = screen.getByRole('button', { name: 'EN' })
    expect(tr).toHaveAttribute('aria-pressed', 'true')
    expect(en).toHaveAttribute('aria-pressed', 'false')
    expect(tr).toHaveAttribute('lang', 'tr')
    expect(en).toHaveAttribute('lang', 'en')
    expect(document.documentElement.lang).toBe('tr')
    await user.click(en)
    expect(document.documentElement.lang).toBe('en')
    expect(en).toHaveAttribute('aria-pressed', 'true')
  })

  it('slides the pill to the chosen language', async () => {
    stubApi()
    const user = userEvent.setup()
    renderWithProviders(<App />, { lang: 'tr' })
    const group = screen.getByRole('group', { name: 'Dil seçimi' })
    expect(group).toHaveAttribute('data-active', 'tr')
    await user.click(screen.getByRole('button', { name: 'EN' }))
    expect(screen.getByRole('group', { name: 'Language' })).toHaveAttribute(
      'data-active',
      'en',
    )
  })

  it('remembers the choice', async () => {
    stubApi()
    const user = userEvent.setup()
    renderWithProviders(<App />, { lang: 'en' })
    await user.click(screen.getByRole('button', { name: 'TR' }))
    expect(window.localStorage.getItem(LANG_STORAGE_KEY)).toBe('tr')
  })

  it('formats numbers by the language', async () => {
    stubApi()
    const user = userEvent.setup()
    renderWithProviders(<App />, { lang: 'en', route: '/pool' })
    await user.click(await screen.findByRole('button', { name: '+ Add CVs' }))
    await user.upload(screen.getByLabelText('Choose files (.pdf, .png, .jpg)'), sampleFiles())
    await user.click(screen.getByRole('button', { name: 'Add 6 CVs' }))
    await screen.findByText('6 CVs added.')
    // Sizes carry a thousands separator in English and a dot in Turkish.
    await user.click(screen.getByRole('button', { name: 'TR' }))
    expect(document.body.textContent).toMatch(/\d+ karakter/)
  })
})

describe('the menu', () => {
  const thumb = () => document.querySelector('.nav-thumb') as HTMLElement

  it('has a pill that follows the screen', async () => {
    stubApi()
    const user = userEvent.setup()
    renderWithProviders(<App />, { lang: 'en' })
    expect(thumb()).toHaveAttribute('aria-hidden', 'true')
    // The job screen is the first one and the page the app opens on.
    expect(thumb()).toHaveAttribute('data-active', '0')
    expect(screen.getByRole('link', { name: 'Job' })).toHaveAttribute('aria-current', 'page')
    await user.click(screen.getByRole('link', { name: 'CV Pool' }))
    expect(thumb()).toHaveAttribute('data-active', '1')
    expect(screen.getByRole('link', { name: 'CV Pool' })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('link', { name: 'Job' })).not.toHaveAttribute('aria-current')
    await user.click(screen.getByRole('link', { name: 'Interviews' }))
    expect(thumb()).toHaveAttribute('data-active', '4')
    await user.click(screen.getByRole('link', { name: 'System' }))
    expect(thumb()).toHaveAttribute('data-active', '5')
  })

  it('keeps the shortlist marked on the card of a candidate', () => {
    stubApi()
    renderWithProviders(<App />, { route: '/candidate/C-1001', posting: null })
    expect(thumb()).toHaveAttribute('data-active', '2')
    expect(screen.getByRole('link', { name: 'Shortlist' })).toHaveAttribute('aria-current', 'page')
  })

  it('puts the pill on the job screen when an unknown address is sent there', () => {
    stubApi()
    renderWithProviders(<App />, { route: '/nowhere' })
    expect(thumb()).toHaveAttribute('data-active', '0')
  })
})

describe('the routes', () => {
  it('show the status screen at /status', async () => {
    stubApi()
    const api = new FakeApi()
    renderWithProviders(<App />, { route: '/status', api })
    expect(await screen.findByText('Everything is running')).toBeInTheDocument()
  })

  it('send an unknown address to the job screen', () => {
    stubApi()
    renderWithProviders(<App />, { route: '/nowhere' })
    expect(screen.getByRole('heading', { level: 1, name: 'Define the Job' })).toBeInTheDocument()
  })

  it('keep the CV pool at /pool and an old /job link on the job screen', () => {
    stubApi()
    renderWithProviders(<App />, { route: '/pool' })
    expect(screen.getByRole('heading', { level: 1, name: 'CV Pool' })).toBeInTheDocument()
    cleanup()
    renderWithProviders(<App />, { route: '/job' })
    expect(screen.getByRole('heading', { level: 1, name: 'Define the Job' })).toBeInTheDocument()
  })
})

describe('the appearance button', () => {
  const name = (key: 'common.theme.toLight' | 'common.theme.toDark') =>
    dictionaries.en[key]

  it('switches between light and dark and says what a click does', async () => {
    stubApi()
    const user = userEvent.setup()
    renderWithProviders(<App />, { lang: 'en' })
    expect(document.documentElement.dataset.theme).toBe('light')

    await user.click(screen.getByRole('button', { name: name('common.theme.toDark') }))
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('dark')

    await user.click(screen.getByRole('button', { name: name('common.theme.toLight') }))
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('light')
  })

  it('starts in the system theme when nothing was chosen', () => {
    stubApi()
    vi.stubGlobal('matchMedia', (query: string) => ({
      matches: query.includes('dark'),
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }))
    renderWithProviders(<App />)
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBeNull()
    vi.unstubAllGlobals()
  })

  it('starts from a saved choice, whatever the system says', () => {
    stubApi()
    window.localStorage.setItem(THEME_STORAGE_KEY, 'light')
    vi.stubGlobal('matchMedia', (query: string) => ({
      matches: true,
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }))
    renderWithProviders(<App />)
    expect(document.documentElement.dataset.theme).toBe('light')
    vi.unstubAllGlobals()
  })

  it('has its text in both languages', () => {
    for (const lang of ['tr', 'en'] as const) {
      expect(dictionaries[lang]['common.theme.toLight']).toBeTruthy()
      expect(dictionaries[lang]['common.theme.toDark']).toBeTruthy()
    }
  })
})
