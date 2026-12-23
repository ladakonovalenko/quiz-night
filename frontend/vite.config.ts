/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Read VITE_* variables from the single .env in the repo root.
  envDir: '..',
  server: {
    port: 5173,
    // The API on the app's own origin, like in production (S-08: first-party cookies).
    // The backend strips /api itself; sockets keep their /ws path.
    proxy: {
      '/api': { target: process.env.VITE_PROXY_TARGET ?? 'http://localhost:8000' },
      '/ws': { target: process.env.VITE_PROXY_TARGET ?? 'http://localhost:8000', ws: true },
    },
  },
  test: {
    // Logic tests run in Node. Component tests switch to a browser-like DOM with a
    // `// @vitest-environment jsdom` comment at the top of their file.
    environment: 'node',
    include: ['src/**/*.test.{ts,tsx}'],
    coverage: {
      // istanbul, not v8: v8 reported files no test loaded as 0 of 0 lines, which
      // inflated the total (84 % instead of the real ~42 %).
      provider: 'istanbul',
      include: ['src/**/*.{ts,tsx}'],
      exclude: ['src/**/*.test.{ts,tsx}', 'src/main.tsx', 'src/vite-env.d.ts'],
      reporter: ['text-summary', 'text'],
      // A floor, not a goal (audit U-04): just under today's numbers, so CI fails if
      // coverage drops. The host and screen zones are the weak spot (~30-40 %).
      thresholds: { lines: 60, statements: 59, branches: 55, functions: 51 },
    },
  },
})
