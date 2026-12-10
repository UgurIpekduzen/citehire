import { randomBytes, timingSafeEqual } from 'node:crypto'
import { readFileSync } from 'node:fs'
import type { IncomingHttpHeaders } from 'node:http'
import type { Plugin } from 'vite'

// Hands the API key to the page, in development only, so it is not typed in.
// The dev server of `task web` is given the key in DEV_API_TOKEN (only that
// command passes it, see Taskfile.yml). It is a plugin of `vite serve`: a
// build has no such route and the key is never put into the bundle.
//
// Who may ask: a page that was opened by the sign-in link of this run. The
// server makes a code when it starts, prints the link with it and gives the
// key only to a request that brings the code. Until 2026-12-09 the
// browser's own header was enough, and any program of the machine could send
// that header. The browser keeps the key, so the link is opened once.
//
// The older checks stay: only a request the browser marks as coming from the
// same origin (Sec-Fetch-Site), addressed to the loopback host the server is
// bound to. Another site's script gets no answer it can read, and a page
// that reaches the server under another name (DNS rebinding) gets none.
//
// What it cannot stop: a program that runs as the person reads the key from
// `.env` or from this command's output.
export const DEV_KEY_PATH = '/__dev-key'
export const CODE_HEADER = 'x-signin-code'
const HOSTS = new Set(['127.0.0.1:5173', 'localhost:5173'])

function same(given: string | string[] | undefined, code: string) {
  if (typeof given !== 'string' || code === '') return false
  const a = Buffer.from(given)
  const b = Buffer.from(code)
  return a.length === b.length && timingSafeEqual(a, b)
}

// The status and body to answer with: 200 and the key, or 404 and nothing.
export function answer(
  headers: IncomingHttpHeaders,
  method: string | undefined,
  key: string | undefined,
  code: string,
) {
  const sameOrigin = headers['sec-fetch-site'] === 'same-origin'
  const host = typeof headers.host === 'string' ? headers.host : ''
  const asked = method === 'GET' && sameOrigin && HOSTS.has(host)
  if (!asked || !key || !same(headers[CODE_HEADER], code)) return { status: 404, body: '' }
  return { status: 200, body: key }
}

// Where the key comes from: DEV_API_TOKEN, else the file named by
// DEV_API_TOKEN_FILE, read at each request. The file is for the start with
// Docker alone (docker-compose.yaml, profile app): the API makes its token
// after this server may have started, and the server must not hold a copy
// of a token the API replaces.
export function keyFrom(env: NodeJS.ProcessEnv = process.env): () => string | undefined {
  return () => {
    const direct = env.DEV_API_TOKEN?.trim()
    if (direct) return direct
    if (!env.DEV_API_TOKEN_FILE) return undefined
    try {
      return readFileSync(env.DEV_API_TOKEN_FILE, 'utf8').trim() || undefined
    } catch {
      return undefined
    }
  }
}

export function devKey(
  key: () => string | undefined = keyFrom(),
  // `task start` makes the code itself, to open the browser with it.
  code: string = process.env.DEV_SIGNIN_CODE || randomBytes(24).toString('base64url'),
): Plugin {
  return {
    name: 'citehire-dev-key',
    apply: 'serve',
    configureServer(server) {
      server.middlewares.use(DEV_KEY_PATH, (req, res) => {
        const { status, body } = answer(req.headers, req.method, key()?.trim(), code)
        res.statusCode = status
        res.setHeader('Cache-Control', 'no-store')
        res.setHeader('Content-Type', 'text/plain; charset=utf-8')
        res.end(body)
      })
      // No key and no file named: nothing to hand out, no link to print.
      if (!key()?.trim() && !process.env.DEV_API_TOKEN_FILE) return
      // After Vite's own lines, so the link is the last thing on the screen.
      server.httpServer?.once('listening', () => {
        setTimeout(() => {
          server.config.logger.info(
            `\n  Open the application with this link (once for each browser):\n` +
              `  http://127.0.0.1:5173/#signin=${code}\n`,
          )
        }, 200)
      })
    },
  }
}
