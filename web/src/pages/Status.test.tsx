import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Health, HealthComponent } from '../api/client'
import { FakeApi, HEALTHY, renderWithProviders } from '../test/render'
import { REFRESH_SECONDS, Status } from './Status'

function withPart(id: string, change: Partial<HealthComponent>): Health['components'] {
  return HEALTHY.components.map((c) => (c.id === id ? { ...c, ...change } : c))
}

async function show(health: Health = HEALTHY, lang: 'tr' | 'en' = 'en') {
  const api = new FakeApi()
  api.health = health
  renderWithProviders(<Status api={api} />, { lang })
  return { api, user: userEvent.setup() }
}

afterEach(() => vi.useRealTimers())

describe('the status screen', () => {
  it('says everything is running and shows the parts with their facts', async () => {
    await show()
    expect(await screen.findByText('Everything is running')).toBeInTheDocument()
    const model = screen.getByRole('article', { name: 'Local model' })
    expect(within(model).getByText('Healthy')).toBeInTheDocument()
    expect(within(model).getByText('qwen3:8b · context 8,192 · GPU memory 9.4 GB')).toBeInTheDocument()
    expect(screen.getByText('7 records · only the approval service can open it; the agent cannot reach it')).toBeInTheDocument()
    expect(screen.getByText('2 postings · 7 CVs')).toBeInTheDocument()
    expect(screen.getByText('5 tools offered')).toBeInTheDocument()
    expect(screen.getByText('Demo mode · synthetic data', { selector: '.chip' })).toBeInTheDocument()
  })

  it('shows the identity store as locked, never as healthy', async () => {
    await show()
    const identity = await screen.findByRole('article', { name: 'Identity store' })
    expect(within(identity).getByText('Locked · protected')).toHaveClass('chip', 'ok')
    expect(within(identity).queryByText('Healthy')).not.toBeInTheDocument()
  })

  it('says the core runs when an optional service does not answer, and offers a retry', async () => {
    const { user } = await show({
      ...HEALTHY,
      status: 'degraded',
      components: withPart('traces', { status: 'down' }),
    })
    expect(await screen.findByText('The core is running')).toBeInTheDocument()
    expect(screen.getByText(/not affected/, { selector: 'span' })).toBeInTheDocument()
    const traces = screen.getByRole('article', { name: 'Trace viewer' })
    expect(within(traces).getByText('Not answering')).toBeInTheDocument()
    expect(within(traces).getByText('The core is not affected')).toBeInTheDocument()
    await user.click(within(traces).getByRole('button', { name: 'Try again' }))
  })

  it('names the core services that are not running', async () => {
    await show({
      ...HEALTHY,
      status: 'down',
      components: withPart('model', { status: 'down', facts: { name: 'qwen3:8b', pulled: false } }),
    })
    expect(await screen.findByText('A core service is not running')).toBeInTheDocument()
    expect(screen.getByText(/Not running: Local model\./)).toBeInTheDocument()
    const model = screen.getByRole('article', { name: 'Local model' })
    expect(within(model).getByText('Not running')).toBeInTheDocument()
    expect(within(model).getByText('task pull-model', { selector: 'code' })).toBeInTheDocument()
    expect(within(model).queryByText(/`/)).not.toBeInTheDocument()
  })

  it('tells a model that is not loaded from one that is gone', async () => {
    await show({
      ...HEALTHY,
      components: withPart('model', {
        facts: { name: 'qwen3:8b', pulled: true, loaded: false, context: null, vram_mib: null },
      }),
    })
    expect(await screen.findByText('qwen3:8b · not loaded, loaded on first use')).toBeInTheDocument()
  })

  it('says the mail catcher is open without its page, or down', async () => {
    await show({
      ...HEALTHY,
      components: withPart('mail', { facts: { web: false } }),
    })
    expect(await screen.findByText('SMTP is open; the web page does not answer')).toBeInTheDocument()
  })

  it('lists the start-up checks with their result and the unknown one apart', async () => {
    await show({
      ...HEALTHY,
      startup: [
        { id: 'ollama_version', ok: false, detail: 'running 0.1.0, pinned 0.24.0' },
        { id: 'model_digest', ok: true, detail: 'matches the pinned build' },
        { id: 'context_window', ok: null, detail: 'model not loaded' },
        { id: 'data_mode', ok: true, detail: 'demo' },
      ],
    })
    const checks = (await screen.findByRole('heading', { name: 'Start-up Check' })).closest('section') as HTMLElement
    const version = within(checks).getByText('The Ollama version is pinned').closest('li') as HTMLElement
    expect(within(version).getByText('Failed')).toBeInTheDocument()
    expect(within(version).getByText('running 0.1.0, pinned 0.24.0')).toBeInTheDocument()
    const windowRow = within(checks).getByText('The context window is the configured one').closest('li') as HTMLElement
    expect(within(windowRow).getByText('Unknown')).toBeInTheDocument()
    expect(within(checks).getAllByText('Passed')).toHaveLength(2)
  })

  it('writes the start-up checks in the page language', async () => {
    await show(
      {
        ...HEALTHY,
        startup: [
          {
            id: 'ollama_version',
            ok: true,
            detail: 'running 0.24.0, pinned 0.24.0',
            facts: { running: '0.24.0', pinned: '0.24.0' },
          },
          { id: 'model_digest', ok: true, detail: 'matches the pinned build', facts: { state: 'matches' } },
          {
            id: 'context_window',
            ok: true,
            detail: 'server reports 8192, configured 8192',
            facts: { reported: 8192, configured: 8192 },
          },
          { id: 'data_mode', ok: true, detail: 'demo', facts: { mode: 'demo' } },
        ],
      },
      'tr',
    )
    const checks = (await screen.findByRole('heading', { name: 'Başlangıç Kontrolü' })).closest('section') as HTMLElement
    expect(within(checks).getByText('çalışan 0.24.0 · sabit 0.24.0')).toBeInTheDocument()
    expect(within(checks).getByText('sabitlenen sürümle aynı')).toBeInTheDocument()
    expect(within(checks).getByText('sunucu 8.192 · ayar 8.192')).toBeInTheDocument()
    expect(within(checks).queryByText(/server reports/)).not.toBeInTheDocument()
    expect(within(checks).getByText('task check', { selector: 'code' })).toBeInTheDocument()
  })

  it('names the team under the title and leads to it', async () => {
    const api = new FakeApi()
    renderWithProviders(<Status api={api} />, { api })
    const line = await screen.findByText(/Team \(2\): Ayşe, Mert/)
    expect(within(line).getByRole('link', { name: 'Edit the team ↓' })).toHaveAttribute('href', '#team')
  })

  it('warns under the title when the team is empty', async () => {
    const api = new FakeApi()
    api.team = []
    renderWithProviders(<Status api={api} />, { api })
    const line = await screen.findByText(/The team list is empty/, { selector: 'p.head-line' })
    expect(line).toHaveClass('notice', 'bad')
    expect(within(line).getByRole('link', { name: 'Add a person ↓' })).toBeInTheDocument()
  })

  it('shows the run mode by its label alone', async () => {
    // The sentence under the title said the label again; a pause is a label.
    await show({
      ...HEALTHY,
      mode: { data: 'real', cloud_paused: true },
    })
    expect(
      await screen.findByText('Real mode · data never leaves your computer', { selector: '.chip' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Cloud calls paused', { selector: '.chip.warn' })).toBeInTheDocument()
    expect(screen.queryByText(/Real mode: cloud calls are closed/)).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Run Mode' })).not.toBeInTheDocument()
  })

  it('says so when the API cannot be reached', async () => {
    const api = new FakeApi()
    api.unreachable = true
    renderWithProviders(<Status api={api} />)
    expect(await screen.findByText('The API cannot be reached')).toBeInTheDocument()
    expect(screen.getByText('task api', { selector: 'code' })).toBeInTheDocument()
  })

  it('checks again when asked and shows the new state', async () => {
    const { api, user } = await show()
    await screen.findByText('Everything is running')
    api.health = { ...HEALTHY, status: 'degraded', components: withPart('mail', { status: 'down', facts: { web: false } }) }
    await user.click(screen.getByRole('button', { name: 'Check now' }))
    expect(await screen.findByText('The core is running')).toBeInTheDocument()
  })

  it('reads the team again at the same pace', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const api = new FakeApi()
    renderWithProviders(<Status api={api} />, { api })
    await screen.findByText(/Team \(2\): Ayşe, Mert/)
    api.team = [...api.team, { id: 9, name: 'Selin', role: 'Recruiter' }]
    await vi.advanceTimersByTimeAsync(REFRESH_SECONDS * 1000)
    expect(await screen.findByText(/Team \(3\): Ayşe, Mert, Selin/)).toBeInTheDocument()
  })

  it('asks again at its own pace and not while the tab is hidden', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const api = new FakeApi()
    const read = vi.spyOn(api, 'readHealth')
    renderWithProviders(<Status api={api} />)
    await waitFor(() => expect(read).toHaveBeenCalledTimes(1))
    await vi.advanceTimersByTimeAsync(REFRESH_SECONDS * 1000)
    await waitFor(() => expect(read).toHaveBeenCalledTimes(2))
    Object.defineProperty(document, 'hidden', { value: true, configurable: true })
    await vi.advanceTimersByTimeAsync(REFRESH_SECONDS * 1000)
    expect(read).toHaveBeenCalledTimes(2)
    Object.defineProperty(document, 'hidden', { value: false, configurable: true })
  })

  it('is written in Turkish too', async () => {
    await show(HEALTHY, 'tr')
    expect(await screen.findByText('Her şey çalışıyor')).toBeInTheDocument()
    expect(screen.getByRole('article', { name: 'Yerel model' })).toBeInTheDocument()
    expect(screen.getByText('qwen3:8b · bağlam 8.192 · GPU bellek 9,4 GB')).toBeInTheDocument()
    expect(screen.getByText('Kilitli · korunuyor')).toBeInTheDocument()
    expect(screen.getByText(/asistan erişemez/)).toBeInTheDocument()
    expect(screen.getByText('Başlangıç Kontrolü')).toBeInTheDocument()
    expect(screen.getByText('Demo modu · sentetik veri', { selector: '.chip' })).toBeInTheDocument()
  })
})
