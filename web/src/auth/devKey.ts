// Asks the development server for the API key (web/dev-key.ts). Gives null
// when there is none: a server not started with `task web`, a build, or any
// answer other than 200. Nothing here runs in a build (main.tsx passes it
// on only in development).
export async function fetchDevKey(): Promise<string | null> {
  try {
    const reply = await fetch('/__dev-key', { cache: 'no-store' })
    if (!reply.ok) return null
    const key = (await reply.text()).trim()
    return key === '' ? null : key
  } catch {
    return null
  }
}
