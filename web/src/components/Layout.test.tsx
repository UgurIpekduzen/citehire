/** The top bar's red dot on the System item: a core part down or a violation. */
import { act, screen } from '@testing-library/react'
import { Route, Routes } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Health } from '../api/client'
import { FakeApi, HEALTHY, renderWithProviders } from '../test/render'
import { Layout } from './Layout'

const DOWN_NAME = 'System: a core service is not running'

// A health answer with one part's status changed.
function withPart(id: string, status: 'ok' | 'down', overall: Health['status']): Health {
  return {
    ...HEALTHY,
    status: overall,
    components: HEALTHY.components.map((c) => (c.id === id ? { ...c, status } : c)),
  }
}

// The top bar alone, on a screen with nothing in it.
function show(api: FakeApi, token: string | null = 'a-token') {
  renderWithProviders(
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<p>screen</p>} />
      </Route>
    </Routes>,
    { api, token },
  )
}

afterEach(() => {
  vi.useRealTimers()
})

describe('the System item of the top bar', () => {
  it('has no dot while everything runs', async () => {
    const api = new FakeApi()
    show(api)
    expect(await screen.findByRole('link', { name: 'System' })).toBeInTheDocument()
    expect(document.querySelector('.nav-alert')).toBeNull()
  })

  it('shows a dot when a core part is down', async () => {
    const api = new FakeApi()
    api.health = withPart('model', 'down', 'down')
    show(api)
    expect(await screen.findByRole('link', { name: DOWN_NAME })).toBeInTheDocument()
    expect(document.querySelector('.nav-alert')).not.toBeNull()
  })

  it('shows no dot for a down optional part', async () => {
    // Mail or traces down stop nothing a person does.
    const api = new FakeApi()
    api.health = withPart('traces', 'down', 'degraded')
    show(api)
    await act(async () => {})
    expect(screen.getByRole('link', { name: 'System' })).toBeInTheDocument()
    expect(document.querySelector('.nav-alert')).toBeNull()
  })

  it('shows a dot when the record check finds a violation', async () => {
    const api = new FakeApi()
    api.readAudit = async () => ({ ...(await new FakeApi().readAudit()), violations: 1 })
    show(api)
    expect(await screen.findByRole('link', { name: 'System: the record audit found a violation' })).toBeInTheDocument()
  })

  it('reads no record check without the key', async () => {
    const api = new FakeApi()
    const read = vi.spyOn(api, 'readAudit')
    show(api, null)
    await act(async () => {})
    expect(read).not.toHaveBeenCalled()
    expect(document.querySelector('.nav-alert')).toBeNull()
  })

  it('shows a dot when the API does not answer', async () => {
    const api = new FakeApi()
    api.unreachable = true
    show(api)
    expect(await screen.findByRole('link', { name: DOWN_NAME })).toBeInTheDocument()
  })

  it('asks again at the pace of the System page', async () => {
    // A service that stops while a person works shows without a reload.
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const api = new FakeApi()
    show(api)
    expect(await screen.findByRole('link', { name: 'System' })).toBeInTheDocument()
    api.health = withPart('ocr', 'down', 'down')
    await act(async () => {
      vi.advanceTimersByTime(30_000)
    })
    expect(await screen.findByRole('link', { name: DOWN_NAME })).toBeInTheDocument()
  })
})
