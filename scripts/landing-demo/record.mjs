// Records the landing page's feature clips from the demo portal: `node record.mjs [clip...]`.
//
// Drives the installed Google Chrome with Playwright and captures each flow as screencast
// frames (`.state/frames/<clip>/`, with an ffconcat list of their timings) for encode.sh to
// turn into video. A drawn cursor shows where the clicks go. Needs the demo API running on
// the full database (port 8010) and, for the import clip, on an empty one (port 8011); see
// README.md. The clips change the demo data (an application is created, a note logged):
// seed again before recording again.

import { chromium } from 'playwright'
import { mkdir, readFile, rm, writeFile } from 'node:fs/promises'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))
const FRAMES = join(HERE, '.state', 'frames')
const FULL = process.env.DEMO_URL ?? 'http://localhost:8010'
const EMPTY = process.env.DEMO_EMPTY_URL ?? 'http://localhost:8011'
const ACCOUNT = { username: 'demo', password: 'magpie-demo-2026' } // demo_data.py
const CV_PDF = join(HERE, 'fixtures', 'alex-kowalski-cv.pdf')
const VIEWPORT = { width: 1280, height: 800 }

/** A cursor the screencast can see (the real one is not drawn into frames), with a ripple on click. */
const CURSOR = `
addEventListener('DOMContentLoaded', () => {
  const style = document.createElement('style')
  style.textContent = \`
    #demo-cursor { position: fixed; z-index: 2147483647; left: 0; top: 0; width: 22px; height: 22px;
      pointer-events: none; transform: translate(-100px, -100px); transition: none; }
    #demo-cursor svg { filter: drop-shadow(0 1px 2px rgba(0,0,0,.45)); }
    .demo-ripple { position: fixed; z-index: 2147483646; width: 34px; height: 34px; margin: -17px 0 0 -17px;
      border-radius: 50%; border: 2px solid #f6c445; pointer-events: none; animation: demo-ripple .5s ease-out forwards; }
    @keyframes demo-ripple { from { transform: scale(.3); opacity: 1 } to { transform: scale(1.4); opacity: 0 } }\`
  document.head.append(style)
  const cursor = document.createElement('div')
  cursor.id = 'demo-cursor'
  cursor.innerHTML = '<svg viewBox="0 0 24 24" width="22" height="22"><path d="M4 2l15 11.5-6.6 1.1L16 21.6l-3 1.4-3.6-7.1L4 20z" fill="#fff" stroke="#1d1838" stroke-width="1.4" stroke-linejoin="round"/></svg>'
  document.body.append(cursor)
  addEventListener('mousemove', (e) => { cursor.style.transform = \`translate(\${e.clientX - 3}px, \${e.clientY - 2}px)\` }, true)
  addEventListener('mousedown', (e) => {
    const ring = document.createElement('div')
    ring.className = 'demo-ripple'
    ring.style.left = e.clientX + 'px'
    ring.style.top = e.clientY + 'px'
    document.body.append(ring)
    setTimeout(() => ring.remove(), 600)
  }, true)
})`

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/** Helpers bound to one page: human-paced pointer and keyboard. */
function actor(page) {
  let at = { x: VIEWPORT.width / 2, y: VIEWPORT.height / 2 }
  const center = async (target) => {
    const locator = typeof target === 'string' ? page.locator(target).first() : target
    await locator.waitFor({ state: 'visible' })
    await locator.scrollIntoViewIfNeeded()
    const box = await locator.boundingBox()
    return { x: box.x + box.width / 2, y: box.y + box.height / 2 }
  }
  const glide = async (to) => {
    const distance = Math.hypot(to.x - at.x, to.y - at.y)
    await page.mouse.move(to.x, to.y, { steps: Math.max(8, Math.round(distance / 14)) })
    at = to
  }
  return {
    async show() {
      await page.mouse.move(at.x, at.y)
    },
    async hover(target, dwell = 400) {
      await glide(await center(target))
      await pause(dwell)
    },
    async click(target, dwell = 250) {
      await glide(await center(target))
      await pause(dwell)
      await page.mouse.down()
      await pause(70)
      await page.mouse.up()
    },
    async type(text, delay = 38) {
      await page.keyboard.type(text, { delay })
    },
    /** Scroll the page's main column by `dy` pixels, smoothly. */
    async scroll(dy, steps = 14) {
      for (let i = 0; i < steps; i++) {
        await page.mouse.wheel(0, dy / steps)
        await pause(22)
      }
    },
    async away() {
      await glide({ x: VIEWPORT.width - 120, y: VIEWPORT.height - 90 })
    },
  }
}

/** Captures the page as JPEG frames until `stop()`; returns the frame list's path. */
async function screencast(page, name) {
  const dir = join(FRAMES, name)
  await rm(dir, { recursive: true, force: true })
  await mkdir(dir, { recursive: true })
  const cdp = await page.context().newCDPSession(page)
  const frames = []
  const writes = []
  cdp.on('Page.screencastFrame', ({ data, metadata, sessionId }) => {
    const file = `f${String(frames.length).padStart(5, '0')}.jpg`
    frames.push({ file, t: metadata.timestamp })
    writes.push(writeFile(join(dir, file), Buffer.from(data, 'base64')))
    cdp.send('Page.screencastFrameAck', { sessionId }).catch(() => {})
  })
  await cdp.send('Page.startScreencast', {
    format: 'jpeg',
    quality: 92,
    maxWidth: VIEWPORT.width * 2,
    maxHeight: VIEWPORT.height * 2,
  })
  return async () => {
    const end = Date.now() / 1000
    await cdp.send('Page.stopScreencast')
    await Promise.all(writes)
    // ffconcat: each frame shown until the next one; the last one held briefly. Frames can
    // arrive a little out of order, so they are put in the order they were drawn first.
    const shown = [...frames].sort((a, b) => a.t - b.t)
    const lines = ['ffconcat version 1.0']
    shown.forEach((frame, i) => {
      const next = shown[i + 1]?.t ?? Math.max(end, frame.t + 0.5)
      lines.push(`file ${frame.file}`, `duration ${Math.max(0.001, next - frame.t).toFixed(4)}`)
    })
    lines.push(`file ${shown.at(-1).file}`)
    const list = join(dir, 'frames.ffconcat')
    await writeFile(list, lines.join('\n') + '\n')
    console.log(`${name}: ${frames.length} frames, ${(end - shown[0].t).toFixed(1)}s`)
    return list
  }
}

async function signedInPage(browser, base, path, stored = {}) {
  const context = await browser.newContext({ viewport: VIEWPORT, deviceScaleFactor: 2, colorScheme: 'dark' })
  const values = { 'cv-theme': 'dark', 'cv-jobs-inbox-mode': 'list', ...stored }
  await context.addInitScript((pairs) => {
    for (const [key, value] of Object.entries(pairs)) localStorage.setItem(key, value)
  }, values)
  await context.addInitScript(CURSOR)
  const login = await context.request.post(`${base}/api/auth/login`, { data: ACCOUNT })
  if (!login.ok()) throw new Error(`login at ${base} failed: ${login.status()}`)
  const page = await context.newPage()
  await page.goto(`${base}${path}`)
  await page.waitForLoadState('networkidle')
  return page
}

/* ------------------------------------------------------------------ the clips */

const CLIPS = {
  /** 1. The first-run wizard reads the CV into the career timeline. */
  async import(browser) {
    const context = await browser.newContext({ viewport: VIEWPORT, deviceScaleFactor: 2, colorScheme: 'dark' })
    await context.addInitScript(`localStorage.setItem('cv-theme', 'dark')`)
    await context.addInitScript(CURSOR)
    const register = await context.request.post(`${EMPTY}/api/auth/register`, { data: ACCOUNT })
    if (!register.ok()) throw new Error(`register at ${EMPTY} failed (${register.status()}): seed the empty database again`)
    const page = await context.newPage()
    await page.goto(`${EMPTY}/app`)
    await page.getByRole('heading', { name: 'Drop in your CV' }).waitFor()
    await pause(600)
    const me = actor(page)
    await me.show()
    const stop = await screencast(page, 'import')
    await pause(700)
    await me.click(page.locator('.wizard-drop, [role="button"]').first())
    await page.locator('input[type="file"]').setInputFiles({
      name: 'alex-kowalski-cv.pdf',
      mimeType: 'application/pdf',
      buffer: await readFile(CV_PDF),
    })
    await page.locator('.wizard-actions button.primary:not([disabled])').waitFor({ timeout: 60_000 })
    await pause(1200)
    await me.click('.wizard-actions button.primary')
    await page.getByRole('heading', { name: 'Your details' }).waitFor()
    await pause(1600)
    await me.click(page.locator('button[type="submit"]'))
    await page.getByRole('heading', { name: 'Your work history' }).waitFor()
    await pause(2600)
    await me.click(page.locator('button[type="submit"]'))
    await page.getByRole('heading', { name: /all set/ }).waitFor()
    await pause(900)
    await me.click(page.locator('button.auth-submit'))
    await page.waitForLoadState('networkidle')
    await pause(500)
    await me.click(page.getByRole('link', { name: 'My Career' }))
    await page.getByRole('heading', { name: 'My Career' }).waitFor()
    await me.hover(page.locator('.wh-tl-scroll'), 1400)
    await me.hover(page.locator('.wh-tl-scroll'), 0) // re-centres after the page settled
    await me.hover(page.getByText('Senior Backend Engineer').first(), 2200)
    await stop()
    await context.close()
  },

  /** 2. The jobs inbox: scores with their reasons, the matching settings, swiping. */
  async jobs(browser) {
    const page = await signedInPage(browser, FULL, '/app#/jobs')
    const me = actor(page)
    await me.show()
    const stop = await screencast(page, 'jobs')
    await pause(900)
    const row = (title) => page.locator('.job-row, li, [role="listitem"]').filter({ hasText: title }).first()
    await me.hover(row('Senior Python Engineer').locator('.relevance').first(), 3000)
    await me.click(page.locator('.match-summary, button[aria-label^="Job matching"], [title^="Career growth"]').first())
    await page.getByRole('heading', { name: 'Job matching' }).waitFor()
    await pause(700)
    await me.hover(page.getByRole('slider', { name: 'Career growth' }), 800)
    await me.hover(page.locator('.match-modes').getByText('Hybrid'), 900)
    await me.click(page.getByRole('button', { name: 'Close' }))
    await pause(600)
    await me.click(page.getByRole('button', { name: 'Swipe' }))
    await pause(1400)
    await me.click(page.getByRole('button', { name: /^Create an application for/ }))
    await pause(1500)
    await me.click(page.getByRole('button', { name: /^Dismiss/ }))
    await pause(1400)
    await me.away()
    await stop()
    await page.context().close()
  },

  /** 3. A CV picked from the history for one job, every line traceable, adjustable. */
  async cv(browser) {
    const page = await signedInPage(browser, FULL, '/app#/applications')
    const me = actor(page)
    await me.show()
    const stop = await screencast(page, 'cv')
    await pause(700)
    await me.click(page.getByText('Senior Backend Engineer (Python)').first())
    await page.getByRole('tab', { name: /CV settings/i }).waitFor()
    await pause(900)
    await me.click(page.getByRole('tab', { name: /CV settings/i }))
    await pause(1500)
    await me.scroll(330)
    await pause(700)
    const lumen = page.locator('li.pl-card').filter({ hasText: 'Lumen Labs' }).first()
    await me.click(lumen.locator('summary'))
    await pause(3000)
    await me.click(lumen.getByRole('radio', { name: /^Condensed/ }))
    await page.locator('.pl-tailoring-inline').waitFor({ state: 'detached', timeout: 60_000 }).catch(() => {})
    await pause(1200)
    // The role moved into the condensed group: open it to show the one line it became.
    await me.click(page.locator('summary').filter({ hasText: /^Condensed/ }).first())
    await pause(2600)
    await me.scroll(380)
    await pause(2400)
    await me.away()
    await stop()
    await page.context().close()
  },

  /** 4. Applications followed through their interview rounds; Gmail marks the rejections. */
  async tracking(browser) {
    const page = await signedInPage(browser, FULL, '/app#/applications', { 'cv-settings-tab': 'gmail' })
    const me = actor(page)
    await me.show()
    const stop = await screencast(page, 'tracking')
    await pause(900)
    await me.hover(page.locator('.app-status-auto').first(), 1400)
    await me.click(page.getByText('Senior Backend Engineer (Python)').first())
    await page.getByText('Status history', { exact: false }).first().waitFor()
    await pause(1600)
    await me.click(page.getByRole('button', { name: /^Mark round 2 as held/ }))
    await pause(2000)
    await me.click(page.getByRole('link', { name: 'Settings' }))
    await page.getByText(/registered/).first().waitFor()
    await pause(800)
    await me.hover(page.getByText(/Orbital Freight|Python Developer/).first(), 2600)
    await me.away()
    await stop()
    await page.context().close()
  },

  /** 5. The work journal: a line a week, summed up each month into the history. */
  async journal(browser) {
    const page = await signedInPage(browser, FULL, '/app#/employment')
    const me = actor(page)
    await me.show()
    const stop = await screencast(page, 'journal')
    await pause(900)
    await me.click(page.locator('textarea').first())
    await me.type('Led the PostgreSQL 17 upgrade for the ledger with zero downtime') // demo_data.JOURNAL_LIVE_NOTE
    await pause(500)
    await me.click(page.getByRole('button', { name: /Log it/ }))
    await pause(1800)
    await me.click(page.locator('button.card-open').first())
    await page.getByText(/Role description from your journal/i).waitFor()
    await pause(1200)
    await page.getByText('zero-downtime PostgreSQL 17').first().waitFor({ timeout: 60_000 })
    await me.scroll(300)
    await pause(3200)
    await me.away()
    await stop()
    await page.context().close()
  },
}

const wanted = process.argv.slice(2)
const names = wanted.length ? wanted : Object.keys(CLIPS)
const unknown = names.filter((n) => !(n in CLIPS))
if (unknown.length) throw new Error(`unknown clip(s): ${unknown.join(', ')}; choose from ${Object.keys(CLIPS).join(', ')}`)

const browser = await chromium.launch({
  channel: 'chrome',
  headless: true,
  // Retina frames: the screencast ignores the context's deviceScaleFactor without it.
  args: ['--force-device-scale-factor=2'],
})
try {
  for (const name of names) await CLIPS[name](browser)
} finally {
  await browser.close()
}
