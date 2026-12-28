import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// The engine serves the built files as they are, with a content security policy that allows nothing inline:
// so no small files as data: addresses, and no preload script.
export default defineConfig({
  plugins: [react()],
  build: { assetsInlineLimit: 0, modulePreload: { polyfill: false }, target: 'es2022' },
  server: {
    host: '127.0.0.1',
    port: 5173,
    // `npm run dev` next to a running engine. The engine checks Host and Origin, so both are turned into its own.
    proxy: {
      '/api': {
        target: `http://127.0.0.1:${process.env.AW_PORT ?? '8717'}`,
        changeOrigin: true,
        headers: { origin: `http://127.0.0.1:${process.env.AW_PORT ?? '8717'}` },
      },
    },
  },
  test: { environment: 'jsdom', include: ['test/**/*.test.{ts,tsx}'], restoreMocks: true },
})
