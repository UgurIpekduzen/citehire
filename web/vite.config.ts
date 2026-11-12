import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'
import { devKey } from './dev-key.ts'

// The dev server runs in a container on the host network (docker-compose.yaml,
// service "web"), where it would listen on every interface unless told
// otherwise: it is bound to the loopback, on the port the API allows as an
// origin (config.API_ALLOWED_ORIGINS). strictPort stops Vite from quietly
// moving to another port, which the API would then refuse.
export default defineConfig({
  plugins: [react(), devKey()],
  server: {
    host: '127.0.0.1',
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
