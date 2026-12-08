// Asks the development server for the API key with the code of the sign-in
// link (web/dev-key.ts). Gives null when there is none: a page not opened by
// the link, a server not started with `task web`, a build, or any answer
// other than 200. Nothing here runs in a build (main.tsx calls it only in
// development).
const MARK = '#signin='

// The code is taken out of the address at once, so that it does not stay in
// the history or get copied with the page's address.
export function takeSigninCode(): string | null {
  const { hash, pathname, search } = window.location
  if (!hash.startsWith(MARK)) return null
  window.history.replaceState(window.history.state, '', pathname + search)
  return hash.slice(MARK.length) || null
}

export async function fetchDevKey(): Promise<string | null> {
  const code = takeSigninCode()
  if (code === null) return null
  try {
    const reply = await fetch('/__dev-key', {
      cache: 'no-store',
      headers: { 'x-signin-code': code },
    })
    if (!reply.ok) return null
    const key = (await reply.text()).trim()
    return key === '' ? null : key
  } catch {
    return null
  }
}

// A link pasted into the open tab changes only the fragment and loads
// nothing: load the page, which reads the code as on a first visit.
export function reloadOnSigninLink(): void {
  window.addEventListener('hashchange', () => {
    if (window.location.hash.startsWith(MARK)) window.location.reload()
  })
}
