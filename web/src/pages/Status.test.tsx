import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Health, HealthComponent } from '../api/client'
import { Route, Routes, useLocation } from 'react-router'
import type { AuditSummary } from '../api/client'
import { FakeApi, HEALTHY, renderWithProviders } from '../test/render'
import { FOLD_KEY, PULL_SECONDS, REFRESH_SECONDS, Status } from './Status'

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

// Every part open, as most tests read the lines of the parts.
beforeEach(() => {
  window.localStorage.setItem(FOLD_KEY, JSON.stringify(['core', 'optional', 'startup']))
})

// A record check with one violation, on request 3 of C-1003.
const BROKEN: AuditSummary = {
  requests: 3,
  carried_out: 1,
  openings: 1,
  violations: 1,
  warnings: 0,
  unapproved: 0,
  findings: [
    {
      severity: 'violation',
      code: 'carried-out-without-opening',
      request_id: 3,
      pseudonym: 'C-1003',
      detail: 'carried out with no opening on the audit table',
    },
  ],
}

// Where a link of the page led.
function Address() {
  const { pathname, search } = useLocation()
  return <p data-testid="address">{pathname + search}</p>
}

describe('the status screen', () => {
  it('says everything is running and shows the parts with their facts', async () => {
    await show()
    expect(await screen.findByText('Everything is running')).toBeInTheDocument()
    const model = screen.getByRole('article', { name: 'Local model' })
    expect(within(model).getByText('Healthy')).toBeInTheDocument()
    expect(within(model).getByText('qwen3:8b · context 8,192 · GPU memory 9.4 GB')).toBeInTheDocument()
    expect(screen.getByText('7 records · only the approval service can open it · record audit clean (0 openings checked)')).toBeInTheDocument()
    expect(screen.getByText('2 postings · 7 CVs')).toBeInTheDocument()
    expect(screen.getByText('5 tools offered')).toBeInTheDocument()
    expect(screen.getByText('Demo mode · synthetic data', { selector: '.chip' })).toBeInTheDocument()
  })

  it('marks the identity store when the record check fails', async () => {
    // The check folds into the card it is about; no card of its own.
    const api = new FakeApi()
    api.readAudit = async () => BROKEN
    renderWithProviders(
      <Routes>
        <Route path="/" element={<Status api={api} />} />
        <Route path="/approvals" element={<Address />} />
      </Routes>,
      { api },
    )
    const user = userEvent.setup()
    expect(await screen.findByText('The record audit found a violation')).toBeInTheDocument()
    const identity = screen.getByRole('article', { name: 'Identity store' })
    expect(within(identity).getByText('Audit: 1 violation')).toHaveClass('chip', 'bad')
    expect(screen.queryByRole('article', { name: /record audit/i })).not.toBeInTheDocument()
    const list = within(identity).getByRole('list', { name: 'Findings of the record audit' })
    await user.click(within(list).getByRole('button', { name: /C-1003/ }))
    expect(screen.getByTestId('address')).toHaveTextContent('/approvals?request=3')
  })

  it('reads no record check without the key', async () => {
    const api = new FakeApi()
    const read = vi.spyOn(api, 'readAudit')
    api.health = HEALTHY
    renderWithProviders(<Status api={api} />, { token: null })
    expect(await screen.findByText('Everything is running')).toBeInTheDocument()
    expect(screen.getByText('7 records · only the approval service can open it, the agent cannot reach it')).toBeInTheDocument()
    expect(read).not.toHaveBeenCalled()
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
    expect(screen.getByText(/not affected/, { selector: '.banner span' })).toBeInTheDocument()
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
    expect(within(model).getByText('qwen3:8b is not downloaded')).toBeInTheDocument()
    expect(within(model).queryByText(/task/)).not.toBeInTheDocument()
  })

  it('downloads a missing model from its line', async () => {
    // The page started the download a person ran in a terminal before.
    const { api, user } = await show({
      ...HEALTHY,
      status: 'down',
      components: withPart('model', { status: 'down', facts: { name: 'qwen3:8b', pulled: false } }),
    })
    const model = await screen.findByRole('article', { name: 'Local model' })
    await user.click(within(model).getByRole('button', { name: 'Download the model' }))
    expect(api.pullsStarted).toEqual(['model'])
    expect(await within(model).findByText('The download is starting…')).toBeInTheDocument()
  })

  it('warns that the long CV search model is missing and downloads it', async () => {
    const { api, user } = await show({
      ...HEALTHY,
      status: 'degraded',
      components: withPart('retrieval', {
        status: 'down',
        facts: { name: 'intfloat/multilingual-e5-small', state: 'missing', pulled: false },
      }),
    })
    const part = await screen.findByRole('article', { name: 'Long CV search' })
    expect(within(part).getByText(/Not downloaded\. A CV that is too long/)).toBeInTheDocument()
    expect(within(part).queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
    expect(within(part).queryByText(/task|\.env/)).not.toBeInTheDocument()
    await user.click(within(part).getByRole('button', { name: 'Download the model' }))
    expect(api.pullsStarted).toEqual(['embedding'])
    expect(await within(part).findByText('The download is starting…')).toBeInTheDocument()
  })

  it('says the long CV search files are damaged and offers the download again', async () => {
    await show({
      ...HEALTHY,
      status: 'degraded',
      components: withPart('retrieval', {
        status: 'down',
        facts: { name: 'intfloat/multilingual-e5-small', state: 'damaged', pulled: false },
      }),
    })
    const part = await screen.findByRole('article', { name: 'Long CV search' })
    expect(within(part).getByText(/files are damaged/)).toBeInTheDocument()
    expect(within(part).getByRole('button', { name: 'Download the model' })).toBeInTheDocument()
  })

  it('shows how far the long CV search download got, in megabytes of a gigabyte', async () => {
    const api = new FakeApi()
    api.health = {
      ...HEALTHY,
      status: 'degraded',
      components: withPart('retrieval', {
        status: 'down',
        facts: { name: 'intfloat/multilingual-e5-small', state: 'missing', pulled: false },
      }),
    }
    api.pulls.embedding = {
      name: 'intfloat/multilingual-e5-small',
      state: 'pulling',
      completed: 0.25 * 1024 ** 3,
      total: 0.5 * 1024 ** 3,
    }
    renderWithProviders(<Status api={api} />)
    const part = await screen.findByRole('article', { name: 'Long CV search' })
    expect(await within(part).findByText('0.3 of 0.5 GB downloaded (50%)')).toBeInTheDocument()
  })

  it('names the long CV search part in Turkish and keeps the line short', async () => {
    await show(
      {
        ...HEALTHY,
        status: 'degraded',
        components: withPart('retrieval', {
          status: 'down',
          facts: { name: 'intfloat/multilingual-e5-small', state: 'missing', pulled: false },
        }),
      },
      'tr',
    )
    const part = await screen.findByRole('article', { name: 'Uzun CV arama' })
    expect(within(part).getByText(/İndirilmemiş\. Modelin sınırına/)).toBeInTheDocument()
    expect(within(part).getByRole('button', { name: 'Modeli indirin' })).toBeInTheDocument()
  })

  it('shows how far a download got', async () => {
    const api = new FakeApi()
    api.health = {
      ...HEALTHY,
      status: 'down',
      components: withPart('ocr', { status: 'down', facts: { name: 'deepseek-ocr', pulled: false } }),
    }
    const gib = 1024 ** 3
    api.pulls.ocr = { name: 'deepseek-ocr', state: 'pulling', completed: 1.5 * gib, total: 6 * gib }
    renderWithProviders(<Status api={api} />)
    const ocr = await screen.findByRole('article', { name: 'OCR' })
    expect(await within(ocr).findByText('1.5 of 6 GB downloaded (25%)')).toBeInTheDocument()
    expect(within(ocr).getByRole('progressbar', { name: 'Downloading deepseek-ocr' })).toHaveAttribute('value', String(1.5 * gib))
    expect(within(ocr).queryByRole('button', { name: 'Download the model' })).not.toBeInTheDocument()
  })

  it('reads the health again when a download ends', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const api = new FakeApi()
    api.health = {
      ...HEALTHY,
      status: 'down',
      components: withPart('model', { status: 'down', facts: { name: 'qwen3:8b', pulled: false } }),
    }
    api.pulls.model = { name: 'qwen3:8b', state: 'pulling', completed: 0, total: 0 }
    renderWithProviders(<Status api={api} />)
    await screen.findByText('The download is starting…')
    api.pulls.model = { name: 'qwen3:8b', state: 'done', completed: 5, total: 5 }
    api.health = HEALTHY
    await vi.advanceTimersByTimeAsync(PULL_SECONDS * 1000 + 50)
    expect(await screen.findByText('Everything is running')).toBeInTheDocument()
  })

  it('says a download waits its turn', async () => {
    const api = new FakeApi()
    api.health = {
      ...HEALTHY,
      status: 'down',
      components: withPart('ocr', { status: 'down', facts: { name: 'deepseek-ocr', pulled: false } }),
    }
    api.pulls.ocr = { name: 'deepseek-ocr', state: 'queued', completed: 0, total: 0 }
    renderWithProviders(<Status api={api} />)
    const ocr = await screen.findByRole('article', { name: 'OCR' })
    expect(await within(ocr).findByText('Queued. It starts when the download before it ends.')).toBeInTheDocument()
    expect(within(ocr).queryByRole('button', { name: 'Download the model' })).not.toBeInTheDocument()
  })

  it('offers no download without the key', async () => {
    const api = new FakeApi()
    api.health = {
      ...HEALTHY,
      status: 'down',
      components: withPart('model', { status: 'down', facts: { name: 'qwen3:8b', pulled: false } }),
    }
    renderWithProviders(<Status api={api} />, { token: null })
    const model = await screen.findByRole('article', { name: 'Local model' })
    expect(within(model).queryByRole('button', { name: 'Download the model' })).not.toBeInTheDocument()
    expect(within(model).getByText(/this browser has to be signed in/)).toBeInTheDocument()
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
    expect(await screen.findByText('SMTP is open, but the web page does not answer')).toBeInTheDocument()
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
    const checks = await screen.findByRole('region', { name: 'Start-up check' })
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
    const checks = await screen.findByRole('region', { name: 'Başlangıç kontrolü' })
    expect(within(checks).getByText('çalışan 0.24.0 · sabit 0.24.0')).toBeInTheDocument()
    expect(within(checks).getByText('sabitlenen sürümle aynı')).toBeInTheDocument()
    expect(within(checks).getByText('sunucu 8.192 · ayar 8.192')).toBeInTheDocument()
    expect(within(checks).queryByText(/server reports/)).not.toBeInTheDocument()
    expect(within(checks).getByText(/burada uzun bir istemle ölçülmez/)).toBeInTheDocument()
  })

  it('keeps a passing start-up check in the panel', async () => {
    await show()
    const startup = await screen.findByRole('region', { name: 'Start-up check' })
    const panel = screen.getByText('Developer panel').closest('details')
    expect(panel).not.toHaveAttribute('open')
    expect(panel).toContainElement(startup)
  })

  it('shows a failed start-up check outside the panel', async () => {
    const [first, ...rest] = HEALTHY.startup
    await show({ ...HEALTHY, startup: [{ ...first, ok: false }, ...rest] })
    const startup = await screen.findByRole('region', { name: 'Start-up check' })
    const panel = screen.getByText('Developer panel').closest('details')
    expect(panel).not.toContainElement(startup)
    const core = screen.getByRole('region', { name: 'Core' })
    expect(startup.compareDocumentPosition(core) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('keeps the healthy parts folded at first', async () => {
    window.localStorage.removeItem(FOLD_KEY)
    const api = new FakeApi()
    renderWithProviders(<Status api={api} />, { api })
    const core = await screen.findByRole('region', { name: 'Core' })
    const head = within(core).getByRole('button', { name: /^Core/ })
    expect(head).toHaveAttribute('aria-expanded', 'false')
    expect(within(core).getByText(/healthy$/, { selector: '.chip' })).toBeInTheDocument()
    expect(screen.queryByRole('article', { name: 'API' })).not.toBeInTheDocument()
  })

  it('opens a part and keeps it open in this browser', async () => {
    window.localStorage.removeItem(FOLD_KEY)
    const { user } = await show()
    const core = await screen.findByRole('region', { name: 'Core' })
    await user.click(within(core).getByRole('button', { name: /^Core/ }))
    expect(within(core).getByRole('article', { name: 'API' })).toBeInTheDocument()
    expect(JSON.parse(window.localStorage.getItem(FOLD_KEY) ?? '[]')).toEqual(['core'])
  })

  it('shows a part that is down while it is folded', async () => {
    window.localStorage.removeItem(FOLD_KEY)
    await show({
      ...HEALTHY,
      status: 'down',
      components: withPart('model', { status: 'down', facts: { name: 'qwen3:8b', pulled: true } }),
    })
    const core = await screen.findByRole('region', { name: 'Core' })
    expect(within(core).getByRole('button', { name: /^Core/ })).toHaveAttribute('aria-expanded', 'false')
    expect(within(core).getByRole('article', { name: 'Local model' })).toBeInTheDocument()
    expect(within(core).queryByRole('article', { name: 'API' })).not.toBeInTheDocument()
  })

  it('shows the run mode by its label alone', async () => {
    // The sentence under the title said the label again; a pause is a label.
    await show({
      ...HEALTHY,
      mode: { data: 'real', cloud_paused: true },
    })
    expect(
      await screen.findByText('Real mode · candidate data never leaves your computer', { selector: '.chip' }),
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
    expect(screen.getByText(/the application’s server does not answer/)).toBeInTheDocument()
    expect(screen.queryByText(/task/)).not.toBeInTheDocument()
  })

  it('checks again when asked and shows the new state', async () => {
    const { api, user } = await show()
    await screen.findByText('Everything is running')
    api.health = { ...HEALTHY, status: 'degraded', components: withPart('mail', { status: 'down', facts: { web: false } }) }
    await user.click(screen.getByRole('button', { name: 'Check now' }))
    expect(await screen.findByText('The core is running')).toBeInTheDocument()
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
    expect(screen.getByText(/kayıt denetimi temiz/)).toBeInTheDocument()
    expect(screen.getByText('Başlangıç kontrolü')).toBeInTheDocument()
    expect(screen.getByText('Demo modu · sentetik veri', { selector: '.chip' })).toBeInTheDocument()
  })
})
