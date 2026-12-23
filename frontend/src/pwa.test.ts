// Installable on a phone or a TV browser (audit U-02): manifest, icons, theme colour.
import { readFileSync, existsSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const root = resolve(__dirname, '..')
const html = readFileSync(resolve(root, 'index.html'), 'utf8')

/** Width and height from a PNG's IHDR chunk. */
function pngSize(path: string): [number, number] {
  const bytes = readFileSync(path)
  expect(bytes.subarray(1, 4).toString()).toBe('PNG')
  return [bytes.readUInt32BE(16), bytes.readUInt32BE(20)]
}

describe('web app manifest', () => {
  it('is linked from index.html with a theme colour and an Apple icon', () => {
    expect(html).toMatch(/<link rel="manifest" href="\/manifest.webmanifest"/)
    expect(html).toMatch(/<meta name="theme-color" content="#[0-9a-fA-F]{6}"/)
    expect(html).toMatch(/<link rel="apple-touch-icon" href="\/icons\/apple-touch-icon.png"/)
  })

  it('describes the app and lists icons that exist in the sizes it says', () => {
    const manifest = JSON.parse(readFileSync(resolve(root, 'public/manifest.webmanifest'), 'utf8')) as {
      name: string
      short_name: string
      start_url: string
      display: string
      theme_color: string
      background_color: string
      icons: { src: string; sizes: string; type: string; purpose?: string }[]
    }
    expect(manifest.name).toBe('Quiz Night')
    expect(manifest.start_url).toBe('/')
    expect(manifest.display).toBe('standalone')
    expect(manifest.short_name.length).toBeLessThanOrEqual(12)
    const sizes = manifest.icons.map((icon) => icon.sizes)
    expect(sizes).toEqual(expect.arrayContaining(['192x192', '512x512']))
    expect(manifest.icons.some((icon) => icon.purpose === 'maskable')).toBe(true)
    for (const icon of manifest.icons) {
      const file = resolve(root, 'public', icon.src.replace(/^\//, ''))
      expect(existsSync(file), icon.src).toBe(true)
      expect(pngSize(file).join('x')).toBe(icon.sizes)
    }
  })
})
