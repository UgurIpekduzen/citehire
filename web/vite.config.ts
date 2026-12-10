import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'
import { devHost } from './dev-host.ts'
import { devKey } from './dev-key.ts'

// The dev server runs in a container (docker-compose.yaml, service "web").
// The address it listens on is chosen in dev-host.ts: 0.0.0.0 inside a
// container of its own, where Docker publishes the port on the loopback of
// the machine only, and 127.0.0.1 on the host network. strictPort stops Vite from quietly moving to another port,
// which the API (config.API_ALLOWED_ORIGINS) would then refuse.
export default defineConfig({
  plugins: [react(), devKey()],
  server: {
    host: devHost(),
    port: 5173,
    strictPort: true,
  },
  preview: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
  },
})
