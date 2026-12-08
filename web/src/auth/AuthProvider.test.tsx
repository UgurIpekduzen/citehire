import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as client from '../api/client'
import { AuthProvider, TOKEN_STORAGE_KEY } from './AuthProvider'
import { StrictMode, useEffect } from 'react'
import { useAuth } from './context'

function Probe() {
  const { hasToken, save, forget } = useAuth()
  return (
    <div>
      <p>{hasToken ? 'has a key' : 'no key'}</p>
      <button onClick={() => save('  the-key  ')}>save</button>
      <button onClick={() => save('   ')}>save blank</button>
      <button onClick={forget}>forget</button>
    </div>
  )
}

afterEach(() => vi.restoreAllMocks())

describe('the key from the development server', () => {
  it('is used at once and replaces a stored one', async () => {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, 'old')
    const spy = vi.spyOn(client, 'setAuthToken')
    const devKey = vi.fn().mockResolvedValue('from-dev')
    render(
      <AuthProvider devKey={devKey}>
        <Probe />
      </AuthProvider>,
    )
    await screen.findByText('has a key')
    await vi.waitFor(() => expect(spy).toHaveBeenCalledWith('from-dev'))
    expect(window.localStorage.getItem(TOKEN_STORAGE_KEY)).toBe('from-dev')
  })

  it('fills a page that has no key, and leaves the gate when it has none to give', async () => {
    const { unmount } = render(
      <AuthProvider devKey={() => Promise.resolve('from-dev')}>
        <Probe />
      </AuthProvider>,
    )
    expect(await screen.findByText('has a key')).toBeInTheDocument()
    unmount()
    window.localStorage.removeItem(TOKEN_STORAGE_KEY)
    render(
      <AuthProvider devKey={() => Promise.resolve(null)}>
        <Probe />
      </AuthProvider>,
    )
    await act(async () => {})
    expect(screen.getByText('no key')).toBeInTheDocument()
  })
})

describe('the API key of the approval screen', () => {
  it('starts without one and keeps one for the browser', async () => {
    const user = userEvent.setup()
    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    )
    expect(screen.getByText('no key')).toBeInTheDocument()
    await user.click(screen.getByText('save blank'))
    expect(screen.getByText('no key')).toBeInTheDocument()
    await user.click(screen.getByText('save'))
    expect(screen.getByText('has a key')).toBeInTheDocument()
    // Kept for the browser, so it survives the tab; not in the tab's storage.
    expect(window.localStorage.getItem(TOKEN_STORAGE_KEY)).toBe('the-key')
    expect(window.sessionStorage.getItem(TOKEN_STORAGE_KEY)).toBeNull()
  })

  it('hands the key to the client and takes it back when it is forgotten', async () => {
    const spy = vi.spyOn(client, 'setAuthToken')
    const user = userEvent.setup()
    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    )
    await user.click(screen.getByText('save'))
    expect(spy).toHaveBeenCalledWith('the-key')
    await user.click(screen.getByText('forget'))
    expect(screen.getByText('no key')).toBeInTheDocument()
    expect(spy).toHaveBeenLastCalledWith(null)
    expect(window.localStorage.getItem(TOKEN_STORAGE_KEY)).toBeNull()
  })

  it('reads the key of the browser after a reload or a new tab', () => {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, 'kept')
    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    )
    expect(screen.getByText('has a key')).toBeInTheDocument()
  })

  it('still reads a key that an earlier version kept for the tab only', () => {
    window.sessionStorage.setItem(TOKEN_STORAGE_KEY, 'old')
    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    )
    expect(screen.getByText('has a key')).toBeInTheDocument()
  })

  it('forgets the key everywhere, also the one of an earlier version', async () => {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, 'kept')
    window.sessionStorage.setItem(TOKEN_STORAGE_KEY, 'old')
    const user = userEvent.setup()
    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    )
    await user.click(screen.getByText('forget'))
    expect(window.localStorage.getItem(TOKEN_STORAGE_KEY)).toBeNull()
    expect(window.sessionStorage.getItem(TOKEN_STORAGE_KEY)).toBeNull()
  })

  it('lets go of the key in the client when the page is gone', () => {
    const spy = vi.spyOn(client, 'setAuthToken')
    const { unmount } = render(
      <AuthProvider initial="a-key">
        <Probe />
      </AuthProvider>,
    )
    act(() => unmount())
    expect(spy).toHaveBeenLastCalledWith(null)
  })
})

function Asker() {
  const { hasToken } = useAuth()
  useEffect(() => {
    if (hasToken) void client.api.listApprovals().catch(() => undefined)
  }, [hasToken])
  return null
}

describe('the first request of a screen', () => {
  it('carries the key, also when the screen asks in its own effect', async () => {
    const fetched: Array<string | null> = []
    vi.spyOn(globalThis, 'fetch').mockImplementation((_url, init) => {
      const headers = (init?.headers ?? {}) as Record<string, string>
      fetched.push(headers.Authorization ?? null)
      return Promise.resolve(new Response('[]', { status: 200 }))
    })
    const user = userEvent.setup()
    render(
      <AuthProvider>
        <Probe />
        <Asker />
      </AuthProvider>,
    )
    await user.click(screen.getByText('save'))
    expect(fetched).toEqual(['Bearer the-key'])
  })
})

describe('a page opened with a stored key', () => {
  it('sends it with every request, also in strict mode', async () => {
    // Strict mode, as the dev server runs the page, mounts everything twice.
    // The second first request went out with no key, was refused and the
    // screen then forgot the stored one.
    window.localStorage.setItem(TOKEN_STORAGE_KEY, 'kept')
    const fetched: Array<string | null> = []
    vi.spyOn(globalThis, 'fetch').mockImplementation((_url, init) => {
      const headers = (init?.headers ?? {}) as Record<string, string>
      fetched.push(headers.Authorization ?? null)
      return Promise.resolve(new Response('[]', { status: 200 }))
    })
    render(
      <StrictMode>
        <AuthProvider>
          <Asker />
        </AuthProvider>
      </StrictMode>,
    )
    await act(async () => {})
    expect(fetched.length).toBeGreaterThan(0)
    expect(fetched.every((sent) => sent === 'Bearer kept')).toBe(true)
  })
})
