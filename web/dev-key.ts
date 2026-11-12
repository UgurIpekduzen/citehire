import type { IncomingHttpHeaders } from 'node:http'
import type { Plugin } from 'vite'

// Hands the API key to the page, in development only (the owner's wish of
// 2026-11-12: the key is not typed in on this machine). The dev server of
// `task web` is given the key in DEV_API_TOKEN (only that command passes it,
// see Taskfile.yml) and serves it at /__dev-key to the page of its own
// origin. It is a plugin of `vite serve`: a build has no such route and the
// key is never put into the bundle.
//
// Who may ask: only a request the browser marks as coming from the same
// origin (Sec-Fetch-Site), addressed to the loopback host the server is
// bound to. Another site's script gets no answer it can read, and a page
// that reaches the server under another name (DNS rebinding) gets none.
export const DEV_KEY_PATH = '/__dev-key'
const HOSTS = new Set(['127.0.0.1:5173', 'localhost:5173'])

// The status and body to answer with: 200 and the key, or 404 and nothing.
export function answer(headers: IncomingHttpHeaders, method: string | undefined, key: string | undefined) {
  const sameOrigin = headers['sec-fetch-site'] === 'same-origin'
  const host = typeof headers.host === 'string' ? headers.host : ''
  if (method !== 'GET' || !key || !sameOrigin || !HOSTS.has(host)) return { status: 404, body: '' }
  return { status: 200, body: key }
}

export function devKey(key: string | undefined = process.env.DEV_API_TOKEN): Plugin {
  return {
    name: 'citehire-dev-key',
    apply: 'serve',
    configureServer(server) {
      server.middlewares.use(DEV_KEY_PATH, (req, res) => {
        const { status, body } = answer(req.headers, req.method, key?.trim())
        res.statusCode = status
        res.setHeader('Cache-Control', 'no-store')
        res.setHeader('Content-Type', 'text/plain; charset=utf-8')
        res.end(body)
      })
    },
  }
}
