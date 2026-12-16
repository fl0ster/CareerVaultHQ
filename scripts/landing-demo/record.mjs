// Records the landing page's feature clips from the demo portal: `node record.mjs [clip...]`.
//
// Drives the installed Google Chrome with Playwright and captures each flow as screencast
// frames (`.state/frames/<clip>/`, with an ffconcat list of their timings) for encode.sh to
// turn into video. A drawn cursor shows where the clicks go. Needs the demo API running on
// the full database (port 8010) and, for the import clip, on an empty one (port 8011); see
// README.md; the import clip is recorded in both themes, the light one on a second empty
// database (port 8012), and so are the CV, tracking and journal clips, the light ones on a second
// full database (port 8013). The clips change the demo data (an application is created, a note
// logged, a CV imported): seed again before recording again.

import { chromium } from 'playwright'
import { execFile } from 'node:child_process'
import { promisify } from 'node:util'
import { mkdir, readFile, rm, writeFile } from 'node:fs/promises'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))
const FRAMES = join(HERE, '.state', 'frames')
const FULL = process.env.DEMO_URL ?? 'http://localhost:8010'
const EMPTY = process.env.DEMO_EMPTY_URL ?? 'http://localhost:8011'
const EMPTY_LIGHT = process.env.DEMO_EMPTY_LIGHT_URL ?? 'http://localhost:8012'
// The CV and tracking clips change the data (a CV regenerated, an offer made): their light takes
// run on a second full database.
const FULL_LIGHT = process.env.DEMO_LIGHT_URL ?? 'http://localhost:8013'
const ACCOUNT = { username: 'demo', password: 'magpie-demo-2026' } // demo_data.py
const CV_PDF = join(HERE, 'fixtures', 'alex-kowalski-cv.pdf')
const VIEWPORT = { width: 1280, height: 800 }

const ROOT = join(HERE, '..', '..')

/** `demo.py <command>` on the full demo database (the one the API on port 8010 serves). */
async function demo(command) {
  await promisify(execFile)('uv', ['run', '--quiet', '--project', join(ROOT, 'backend'), 'python', 'demo.py', command], {
    cwd: HERE,
  })
}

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
    @keyframes demo-ripple { from { transform: scale(.3); opacity: 1 } to { transform: scale(1.4); opacity: 0 } }
    #demo-carry { position: absolute; left: 16px; top: 20px; display: flex; align-items: center; gap: 8px;
      padding: 7px 12px 7px 8px; border-radius: 9px; background: #fff; color: #1d1838; white-space: nowrap;
      font: 600 12.5px/1 system-ui, -apple-system, sans-serif; box-shadow: 0 8px 22px -6px rgba(8,5,24,.45), 0 0 0 1px rgba(29,24,56,.1);
      animation: demo-carry .25s ease-out both; }
    #demo-carry b { padding: 4px 5px; border-radius: 4px; background: #d9443b; color: #fff; font-size: 9.5px; letter-spacing: .04em; }
    @keyframes demo-carry { from { opacity: 0; transform: scale(.85) } }\`
  document.head.append(style)
  const cursor = document.createElement('div')
  cursor.id = 'demo-cursor'
  cursor.innerHTML = '<svg viewBox="0 0 24 24" width="22" height="22"><path d="M4 2l15 11.5-6.6 1.1L16 21.6l-3 1.4-3.6-7.1L4 20z" fill="#fff" stroke="#1d1838" stroke-width="1.4" stroke-linejoin="round"/></svg>'
  document.body.append(cursor)
  addEventListener('mousemove', (e) => { cursor.style.transform = \`translate(\${e.clientX - 3}px, \${e.clientY - 2}px)\` }, true)
  // A file held under the cursor, as if dragged in from the desktop: __demoCarry(name), or null to drop it.
  window.__demoCarry = (name) => {
    document.getElementById('demo-carry')?.remove()
    if (!name) return
    const chip = document.createElement('div')
    chip.id = 'demo-carry'
    chip.innerHTML = '<b>PDF</b>'
    chip.append(name)
    cursor.append(chip)
  }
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
    /** Scroll smoothly until `target`'s top is `y` pixels from the top of the window. */
    async reveal(target, y = 140) {
      const locator = typeof target === 'string' ? page.locator(target).first() : target
      await locator.waitFor({ state: 'visible' })
      const box = await locator.boundingBox()
      const dy = box.y - y
      if (Math.abs(dy) > 4) await this.scroll(dy, Math.max(10, Math.round(Math.abs(dy) / 28)))
      await pause(250)
    },
    /** Carry `file` (a path) from the screen's corner and drop it on `target`, as a drag from the desktop would. */
    async drop(target, file, mimeType) {
      const name = file.split('/').at(-1)
      await glide({ x: VIEWPORT.width - 70, y: VIEWPORT.height - 60 })
      await page.evaluate((n) => window.__demoCarry(n), name)
      await pause(450)
      const zone = typeof target === 'string' ? page.locator(target).first() : target
      const to = await center(zone)
      await glide({ x: to.x - 40, y: to.y + 10 })
      const data = await page.evaluateHandle(
        ({ b64, name, mimeType }) => {
          const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))
          const transfer = new DataTransfer()
          transfer.items.add(new File([bytes], name, { type: mimeType }))
          return transfer
        },
        { b64: (await readFile(file)).toString('base64'), name, mimeType },
      )
      await zone.dispatchEvent('dragenter', { dataTransfer: data })
      await zone.dispatchEvent('dragover', { dataTransfer: data })
      await pause(700)
      await page.evaluate(() => window.__demoCarry(null))
      await zone.dispatchEvent('drop', { dataTransfer: data })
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

async function newContext(browser, theme = 'dark', stored = {}) {
  const context = await browser.newContext({ viewport: VIEWPORT, deviceScaleFactor: 2, colorScheme: theme })
  const values = { 'cv-theme': theme, 'cv-jobs-inbox-mode': 'list', ...stored }
  await context.addInitScript((pairs) => {
    for (const [key, value] of Object.entries(pairs)) localStorage.setItem(key, value)
  }, values)
  await context.addInitScript(CURSOR)
  return context
}

async function signedInPage(browser, base, path, stored = {}, theme = 'dark') {
  const context = await newContext(browser, theme, stored)
  const login = await context.request.post(`${base}/api/auth/login`, { data: ACCOUNT })
  if (!login.ok()) throw new Error(`login at ${base} failed: ${login.status()}`)
  const page = await context.newPage()
  await page.goto(`${base}${path}`)
  await page.waitForLoadState('networkidle')
  return page
}

/* ------------------------------------------------------------------ the clips */

/**
 * The CV import, on a fresh install at `base`: the account is set up off camera without a CV
 * or any history (the wizard skipped), then a CV is dropped on My Career's empty timeline.
 */
async function importCv(browser, base, name, theme) {
  const context = await newContext(browser, theme)
  const register = await context.request.post(`${base}/api/auth/register`, { data: ACCOUNT })
  if (!register.ok()) throw new Error(`register at ${base} failed (${register.status()}): seed the empty database again`)
  const done = await context.request.post(`${base}/api/auth/onboarded`)
  if (!done.ok()) throw new Error(`finishing the setup at ${base} failed: ${done.status()}`)
  const page = await context.newPage()
  await page.goto(`${base}/app`)
  await page.waitForLoadState('networkidle')
  await page.getByRole('link', { name: 'My Career' }).waitFor()
  await pause(600)
  const me = actor(page)
  await me.show()
  const stop = await screencast(page, name)
  await pause(900)
  await me.click(page.getByRole('link', { name: 'My Career' }))
  const zone = page.locator('.wh-dropzone')
  await zone.waitFor()
  await pause(1100)
  await me.drop(zone, CV_PDF, 'application/pdf')
  await page.locator('.wh-list').waitFor({ timeout: 60_000 })
  await page.waitForLoadState('networkidle')
  await pause(900)
  await me.hover(page.locator('.wh-tl-scroll'), 1400)
  await me.hover(page.getByText('Senior Backend Engineer').first(), 2200)
  await me.scroll(420)
  await pause(1800)
  await me.away()
  await stop()
  await context.close()
}

/** The jobs clip, in `theme`; the incoming jobs (demo_data.INCOMING_JOBS) arrive as it records. */
async function jobs(browser, theme) {
  await demo('reset-incoming')
  const page = await signedInPage(browser, FULL, '/app#/jobs', {}, theme)
  const me = actor(page)
  await me.show()
  const stop = await screencast(page, theme === 'dark' ? 'jobs' : `jobs-${theme}`)
  await pause(700)
  const arrived = demo('incoming')
  await me.hover(page.locator('.worker-toggle'), 0)
  await arrived
  // The pills ride in from the left and the magpie takes them one by one: its panel lists
  // the job being scored and the ones waiting.
  await page.locator('.ticker-chip').first().waitFor({ timeout: 15_000 })
  await pause(1500)
  await me.click(page.locator('.worker-toggle'))
  await pause(2800)
  await page.keyboard.press('Escape')
  await me.hover(page.locator('.job-row').nth(3), 0)
  const row = (title) => page.locator('li').filter({ hasText: title }).first()
  await row('Senior Backend Engineer, Payments API').waitFor({ timeout: 30_000 })
  await page.locator('.ticker-chip').first().waitFor({ state: 'detached', timeout: 30_000 }).catch(() => {})
  await pause(900)
  const best = row('Senior Backend Engineer, Payments API').locator('.relevance').first()
  await me.click(best)
  await pause(3200)
  await me.hover(page.locator('.nav-pill.finds'), 1400)
  await me.click(page.getByRole('button', { name: 'Swipe' }))
  await pause(1800)
  await me.click(page.getByRole('button', { name: /^Create an application for/ }))
  await pause(1500)
  await me.click(page.getByRole('button', { name: /^Dismiss/ }))
  await pause(1400)
  await me.away()
  await pause(400)
  await stop()
  await page.context().close()
}

/**
 * The CV of one application, in CV Settings: the headline and summary written for the job, a
 * role's tailored description beside its work history, then the overlaps (demo_data: Lumen Labs
 * trimmed at the notice period, a freelance gig dropped for the Fjord Systems role it ran
 * alongside) on the timeline and in their cards. Then the headline is rewritten and the CV
 * regenerated with it.
 */
async function tailorCv(browser, base, name, theme) {
  const page = await signedInPage(browser, base, '/app#/applications', {}, theme)
  const me = actor(page)
  await me.show()
  const stop = await screencast(page, name)
  await pause(500)
  await me.click(page.getByText('Senior Backend Engineer (Python)').first())
  await page.getByRole('tab', { name: /CV settings/i }).waitFor()
  await pause(500)
  await me.click(page.getByRole('tab', { name: /CV settings/i }))
  await pause(600)
  await me.hover(page.locator('.pl-edit-text.pl-summary'), 1200)

  // The current role: its text as tailored for the job, above the history it came from.
  const card = (text) => page.locator('li.pl-card').filter({ hasText: text }).first()
  const senior = card('Mar 2022')
  await me.click(senior.locator('summary'))
  await pause(300)
  await me.reveal(senior, 110)
  await me.hover(senior.locator('.pl-own'), 2000)

  // Lumen Labs ran three months into the Fjord Systems role: the CV ends it the month before.
  const lumen = card('Lumen Labs')
  await me.reveal(lumen, 300)
  await me.click(lumen.locator('summary'))
  await pause(300)
  await me.hover(lumen.locator('.pl-note').first(), 1800)

  // The timeline: what the history holds (faint) and what the CV prints.
  const chart = page.locator('.pl-timeline')
  await me.reveal(chart, 150)
  const row = (text) => chart.locator('g.pl-row').filter({ hasText: text }).locator('.pl-hit')
  await me.hover(row('Lumen'), 1900)
  await me.hover(row('Freelance'), 2100)
  // Its row leads to its card, in the Dropped group.
  await me.click(row('Freelance'))
  await pause(900)
  // Clear of the bar under the page's top bar, the card above the timeline it was dropped from.
  await me.scroll(-150, 8)
  await me.hover(card('Freelance').locator('.pl-segmented'), 1800)

  // An edit, and the CV made again with it.
  await me.scroll(-2400, 20)
  await pause(300)
  await me.click(page.locator('.pl-edit-text.pl-headline'))
  await page.keyboard.press('ControlOrMeta+a')
  await pause(250)
  await me.type('Senior Backend Engineer, Payments', 45)
  await pause(400)
  await me.click(page.locator('.pl-edit-form button[type="submit"]'))
  await page.locator('.app-cv-info.stale').waitFor()
  await pause(500)
  await me.click(page.locator('.app-cv-info.stale'))
  await page.locator('.app-cv-main.generating').waitFor().catch(() => {})
  await page.locator('a.app-cv-main.ready').waitFor({ timeout: 60_000 })
  await pause(400)
  await me.hover(page.locator('.pl-edit-text.pl-headline'), 1800)
  await stop()
  await page.context().close()
}

/**
 * An application followed to an offer: Northwind's rounds are all held (demo_data), the company
 * asks for one more, which is added, named and held. Then, back in the list, the status pill's
 * picker sets the offer (confetti), and the Offers page weighs it against Kestrel Pay's: salary,
 * stack and the career-growth recommendation the worker writes for the new offer.
 */
async function tracking(browser, base, name, theme) {
  const page = await signedInPage(browser, base, '/app#/applications', {}, theme)
  const me = actor(page)
  await me.show()
  const stop = await screencast(page, name)
  await pause(700)
  const northwind = () => page.locator('li.app-item').filter({ hasText: 'Senior Backend Engineer (Python)' }).first()
  await me.hover(northwind().locator('.badge.app-status-control').first(), 900)
  await me.click(northwind().locator('.item-title').first())
  await page.getByRole('button', { name: 'One more round' }).waitFor()
  await pause(1300)

  // One more round, named and held.
  await me.click(page.getByRole('button', { name: 'One more round' }))
  const added = page.locator('li.app-planned').last()
  await added.waitFor()
  await pause(700)
  await me.click(added.locator('.app-round-name'))
  await page.keyboard.press('ControlOrMeta+a')
  await me.type('Call with the CTO', 50)
  await pause(300)
  await page.keyboard.press('Enter')
  await pause(800)
  await me.click(page.getByRole('button', { name: 'Mark round 5 as held' }))
  await page.locator('li.app-planned').waitFor({ state: 'detached' })
  await pause(1500)

  // Back in the list, the offer, from the status pill's picker.
  await me.click(page.getByRole('button', { name: 'Back to applications' }))
  await northwind().waitFor()
  await pause(900)
  await me.click(northwind().locator('.app-status-more'))
  await pause(700)
  await me.click(northwind().locator('.app-status-option').filter({ hasText: /^Offer$/ }))
  await page.locator('.confetti').waitFor()
  await page.locator('.confetti').waitFor({ state: 'detached', timeout: 10_000 })
  await pause(500)

  // Kestrel Pay's offer, assessed already; below it the new one, its recommendation still
  // being written by the worker, then there.
  await me.click(page.getByRole('link', { name: /^Offers/ }))
  const kestrel = page.locator('.offer-card').filter({ hasText: 'Kestrel' })
  const card = page.locator('.offer-card').filter({ hasText: 'Northwind' })
  await card.waitFor()
  await pause(800)
  await me.hover(kestrel.locator('.offer-growth-text'), 2000)
  await me.reveal(card, 90)
  await me.hover(card.locator('.offer-growth'), 0)
  await card.locator('.offer-growth-number').waitFor({ timeout: 30_000 })
  await pause(900)
  await me.hover(card.locator('.offer-growth-text'), 2800)
  await me.away()
  await pause(600)
  await stop()
  await page.context().close()
}

/**
 * The work journal, from the dashboard: the Journal widget's suggestions (drafted from the latest
 * notes) are toggled into a note, a line typed after them (demo_data.JOURNAL_LIVE_PICKS and
 * JOURNAL_LIVE_NOTE) and the note logged. Then the full journal: the note on the position's card,
 * and in its journal the month summed up again with it.
 */
async function journal(browser, base, name, theme) {
  const page = await signedInPage(browser, base, '/app#/dashboard', {}, theme)
  const me = actor(page)
  const widget = page.locator('.quick-log-row').first()
  await widget.locator('.quick-log-pill').first().waitFor()
  await me.show()
  const stop = await screencast(page, name)
  await pause(800)
  await me.hover(widget.locator('.quick-log-week'), 1100)
  for (const pick of ['Reviewed the retry queue metrics', 'Wrote a design doc']) {
    await me.click(widget.locator('.quick-log-pill').filter({ hasText: pick }))
    await pause(650)
  }
  await me.click(widget.locator('input[type="text"]'))
  await me.type('Led the PostgreSQL 17 upgrade for the ledger with zero downtime')
  await pause(500)
  await me.click(widget.getByRole('button', { name: /Log it/ }))
  await widget.locator('.quick-log-done').waitFor()
  await pause(1600)

  // The full journal: the note at the top of the position's card, then its journal.
  await me.click(page.getByRole('link', { name: 'Full journal' }))
  const card = page.locator('.employment-card').first()
  await card.waitFor()
  await pause(700)
  await me.hover(card.locator('.employment-log li').first(), 1600)
  await me.click(card.locator('button.card-open'))
  await page.locator('.journal-view').waitFor()
  await pause(600)
  await me.hover(page.locator('.journal-context'), 0)
  // Summarised again with the new note: the month's summary and its accomplishments.
  const month = page.locator('.journal-month').first()
  await month.getByText(/PostgreSQL 17 upgrade/).first().waitFor({ timeout: 60_000 })
  await pause(1200)
  await me.reveal(month, 120)
  await me.hover(month.locator('.journal-summary > p'), 1600)
  await me.hover(month.locator('.journal-accomplishments li').filter({ hasText: 'PostgreSQL 17' }), 1400)
  await me.click(month.locator('.journal-notes > summary'))
  await pause(500)
  await me.hover(month.locator('.journal-note').first(), 2400)
  await me.away()
  await pause(500)
  await stop()
  await page.context().close()
}

const CLIPS = {
  /** 1. A CV dropped on an empty My Career, read into the career timeline (dark theme). */
  import: (browser) => importCv(browser, EMPTY, 'import', 'dark'),
  /** 1, on the light theme. */
  'import-light': (browser) => importCv(browser, EMPTY_LIGHT, 'import-light', 'light'),

  /** 2. Jobs coming in: a feed sync's jobs ride into the top bar and the magpie scores them
   * one by one, each landing in the inbox list (with its reasons) and on the swipe cards. */
  jobs: (browser) => jobs(browser, 'dark'),
  'jobs-light': (browser) => jobs(browser, 'light'),

  /** 3. A CV picked from the history for one job: its texts beside the history they came from,
   * overlapping roles trimmed or dropped, then an edit and the CV regenerated with it. */
  cv: (browser) => tailorCv(browser, FULL, 'cv', 'dark'),
  'cv-light': (browser) => tailorCv(browser, FULL_LIGHT, 'cv-light', 'light'),

  /** 4. An application followed to an offer: a round added and held, the offer set from the
   * list's status pill (confetti), then weighed against the other offer, AI recommendation included. */
  tracking: (browser) => tracking(browser, FULL, 'tracking', 'dark'),
  'tracking-light': (browser) => tracking(browser, FULL_LIGHT, 'tracking-light', 'light'),

  /** 5. The work journal: a note logged from the dashboard (two suggestions and a line), then the
   * journal, where it joins the month's summary and the role's description. */
  journal: (browser) => journal(browser, FULL, 'journal', 'dark'),
  'journal-light': (browser) => journal(browser, FULL_LIGHT, 'journal-light', 'light'),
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
