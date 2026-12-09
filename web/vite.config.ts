import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'
import { devKey } from './dev-key.ts'

// The dev server runs in a container (docker-compose.yaml, service "web").
// DEV_HOST is the address it listens on: 0.0.0.0 inside a container of its
// own, where Docker publishes the port on the loopback of the machine only,
// and 127.0.0.1 on the host network, where it would otherwise take every
// interface. strictPort stops Vite from quietly moving to another port,
// which the API (config.API_ALLOWED_ORIGINS) would then refuse.
export default defineConfig({
  plugins: [react(), devKey()],
  server: {
    host: process.env.DEV_HOST ?? '127.0.0.1',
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
