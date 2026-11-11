import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as client from '../api/client'
import { AuthProvider, TOKEN_STORAGE_KEY } from './AuthProvider'
import { useEffect } from 'react'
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

describe('the API key of the approval screen', () => {
  it('starts without one and keeps one for the tab only', async () => {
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
    expect(window.sessionStorage.getItem(TOKEN_STORAGE_KEY)).toBe('the-key')
    // Not kept for the machine.
    expect(window.localStorage.getItem(TOKEN_STORAGE_KEY)).toBeNull()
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
    expect(window.sessionStorage.getItem(TOKEN_STORAGE_KEY)).toBeNull()
  })

  it('reads the key of the tab after a reload', () => {
    window.sessionStorage.setItem(TOKEN_STORAGE_KEY, 'kept')
    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    )
    expect(screen.getByText('has a key')).toBeInTheDocument()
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
