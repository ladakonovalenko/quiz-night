/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { createHash } from 'node:crypto'
import { readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { join, relative } from 'node:path'
import { defineConfig, type Plugin } from 'vite'

/**
 * PWA (offline shell): after the build, writes the list of built files into dist/sw.js
 * (public/sw.js has a placeholder) and a version that changes with their content, so a
 * new deploy replaces the old cache. No dependencies: see public/sw.js for the rules.
 */
function serviceWorkerShell(): Plugin {
  let outDir = 'dist'
  return {
    name: 'quiz-night-service-worker',
    apply: 'build',
    configResolved(config) {
      outDir = config.build.outDir
    },
    closeBundle() {
      const files: string[] = []
      const walk = (dir: string) => {
        for (const name of readdirSync(dir)) {
          const path = join(dir, name)
          if (statSync(path).isDirectory()) walk(path)
          else files.push(path)
        }
      }
      walk(outDir)
      const shell = files
        .map((path) => '/' + relative(outDir, path).split('\\').join('/'))
        .filter((url) => url !== '/sw.js' && !url.endsWith('.map'))
        // The app speaks Ukrainian and English: other scripts' font files are never fetched.
        .filter((url) => !/-(greek|vietnamese)-/.test(url))
        .sort()
      const hash = createHash('sha256')
      for (const url of shell) hash.update(url).update(readFileSync(join(outDir, url)))
      const sw = join(outDir, 'sw.js')
      const source = readFileSync(sw, 'utf8')
        .replace('self.__SHELL__', JSON.stringify(['/', ...shell]))
        .replace("'__VERSION__'", `'${hash.digest('hex').slice(0, 12)}'`)
      writeFileSync(sw, source)
    },
  }
}

export default defineConfig({
  plugins: [react(), tailwindcss(), serviceWorkerShell()],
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
      // U-04: the whole app a little under today's numbers, and each zone on its own at ≥ 70 %,
      // so a well-tested zone cannot hide an untested one.
      thresholds: {
        lines: 88,
        statements: 86,
        branches: 82,
        functions: 80,
        'src/zones/host/**': { lines: 70, statements: 70 },
        'src/zones/screen/**': { lines: 70, statements: 70 },
        'src/zones/play/**': { lines: 70, statements: 70 },
      },
    },
  },
})
