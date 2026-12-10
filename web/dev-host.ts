// The address the dev server listens on (web/vite.config.ts).
//
// In a container of its own it listens on DEV_HOST (0.0.0.0 there, for
// Docker to pass the port on; the port is published on the machine's
// loopback only). On the host network (CITEHIRE_NETWORK=host, WSL with
// mirrored networking) every address would be every interface of the
// machine, which mirrored networking puts on the LAN, so there it is the
// loopback whatever DEV_HOST says. Without either it is the loopback.
export function devHost(env: Record<string, string | undefined> = process.env): string {
  if (env.CITEHIRE_NETWORK?.trim() === 'host') return '127.0.0.1'
  return env.DEV_HOST || '127.0.0.1'
}
