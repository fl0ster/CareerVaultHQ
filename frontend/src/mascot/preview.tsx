/* An entry module, not a component library: fast refresh does not apply. */
/* eslint-disable react-refresh/only-export-components */
/**
 * Dev-only preview of the magpie rig (frontend/mascot-preview.html; not in the
 * production build). Used while tuning design/mascot/tools/build_rig.py and to
 * render the sheets in design/mascot/sheets/.
 *
 *   ?view=strips      every animation as a filmstrip of still frames
 *   ?view=live        every mood looping, plus a celebrate button
 *   ?view=usage       the three usage levels, as the app renders them
 *   ?view=backgrounds allowed and forbidden backgrounds
 *   &theme=dark       sunset theme; &size=96 strip size; &frames=8 strip length
 */
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import '../index.css'
import Magpie, { type Mood } from './Magpie.tsx'
import EmptyState from './EmptyState.tsx'
import MagpieSays from './MagpieSays.tsx'
import rigJson from './rig/magpie.json?raw'
import rigAtlas from './rig/magpie.atlas?raw'
import rigImage from './rig/magpie.png'
import { loadRig, SpinePlayer, type Rig } from './spine/player.ts'

const params = new URLSearchParams(location.search)
const view = params.get('view') ?? 'strips'
document.documentElement.dataset.theme = params.get('theme') ?? 'light'

const MOODS: Mood[] = ['idle', 'working', 'waiting', 'error', 'weekend', 'hungry']
/** Celebrate's beats, not even steps: hat falls and lands, blowout pops in, inhale, the big toot and confetti, rolled up, the little toot, pop away, idle. */
const CELEBRATE_AT = [0, 0.3, 0.5, 0.7, 0.85, 1.05, 1.25, 1.5, 1.95, 2.1, 2.5, 2.7, 3]
const page: CSSProperties = {
  minHeight: '100vh',
  padding: 28,
  display: 'grid',
  gap: 22,
  alignContent: 'start',
  background: 'var(--canvas)',
  color: 'var(--text)',
  font: '13px var(--sans, system-ui)',
}
/** The worker's sky per mood, as in the app: waiting and error change the weather. */
const STAGE: Record<string, string | undefined> = {
  waiting: 'var(--stage-warn)',
  error: 'var(--stage-danger)',
  hungry: 'var(--stage-danger)',
}
const label: CSSProperties = { fontWeight: 700, color: 'var(--text-h)', fontSize: 12 }
const disc = (size: number, bg = 'var(--stage)'): CSSProperties => ({
  display: 'grid',
  placeItems: 'center',
  width: size,
  height: size,
  borderRadius: '50%',
  background: bg,
  overflow: 'hidden',
  flex: 'none',
})

function Still({ rig, anim, at, size }: { rig: Rig; anim: string; at: number; size: number }) {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    if (!ref.current) return
    const p = new SpinePlayer(ref.current, rig, { still: true })
    p.resize(size)
    p.play(anim, { at, loop: false })
    return () => p.dispose()
  }, [rig, anim, at, size])
  return <canvas ref={ref} style={{ width: size, height: size }} />
}

function Strips() {
  const [rig, setRig] = useState<Rig | null>(null)
  useEffect(() => {
    void loadRig(rigJson, rigAtlas, rigImage).then(setRig)
  }, [])
  if (!rig) return null
  const size = Number(params.get('size') ?? 96)
  const frames = Number(params.get('frames') ?? 8)
  const names = ['idle', 'blink', 'working', 'waiting', 'error', 'celebrate', 'weekend', 'hungry']
  return (
    <>
      {names.map((name) => {
        const dur = rig.data.animations[name].duration
        const times =
          name === 'celebrate'
            ? CELEBRATE_AT
            : Array.from({ length: frames }, (_, i) =>
                name === 'blink' ? 3.9 + (0.24 * i) / frames : (dur * i) / frames,
              )
        return (
          <div key={name} style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <span style={{ ...label, width: 76 }}>{name}</span>
            {times.map((t) => (
              <div key={t} style={{ display: 'grid', justifyItems: 'center', gap: 2 }}>
                <span style={disc(size, STAGE[name])}>
                  <Still rig={rig} anim={name} at={t} size={size} />
                </span>
                <span style={{ fontSize: 10 }}>{t.toFixed(2)}s</span>
              </div>
            ))}
          </div>
        )
      })}
    </>
  )
}

function Live() {
  const [party, setParty] = useState(false)
  return (
    <>
      <div style={{ display: 'flex', gap: 18 }}>
        {MOODS.map((m) => (
          <div key={m} className={`worker mood-${m}`} style={{ display: 'grid', gap: 6, justifyItems: 'center' }}>
            <span className="worker-stage">
              <Magpie mood={m} size={72} />
            </span>
            <span style={label}>{m}</span>
          </div>
        ))}
      </div>
      <div style={{ display: 'flex', gap: 14, alignItems: 'center' }}>
        <span className="worker-stage">
          <Magpie size={72} celebrate={party} onCelebrateEnd={() => setParty(false)} />
        </span>
        <button type="button" onClick={() => setParty(true)}>
          Celebrate
        </button>
      </div>
    </>
  )
}

function Level({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return (
    <div style={{ display: 'grid', gap: 10 }}>
      <span style={label}>
        Level {n}: {title}
      </span>
      <div style={{ display: 'flex', gap: 18, alignItems: 'center', flexWrap: 'wrap' }}>{children}</div>
    </div>
  )
}

function Usage() {
  return (
    <>
      <Level n={1} title="Mark (head, static, on sun)">
        <span style={{ display: 'inline-flex', alignItems: 'center', height: 22, borderRadius: 999, paddingLeft: 8, gap: 2, overflow: 'hidden', fontWeight: 700, fontSize: 12, background: 'var(--sun)', color: 'var(--on-sun)' }}>
          10 <Magpie head size={22} />
        </span>
        <span style={{ ...disc(32, 'var(--sun)'), placeItems: 'end center' }}>
          <Magpie head size={24} />
        </span>
        <span style={{ background: 'var(--sun)', color: 'var(--on-sun)', borderRadius: 24, padding: '14px 16px', display: 'flex', gap: 30, alignItems: 'start', fontWeight: 700 }}>
          <span style={{ fontSize: 30 }}>10</span>
          <Magpie head size={30} />
        </span>
        <EmptyState variant="tip">Tip empty state: a sun bulb over the head, for lines that explain.</EmptyState>
      </Level>
      <Level n={2} title="Signature (full bird, animated, on the sky stage)">
        <span className="worker-avatar">
          <Magpie size={40} />
        </span>
        <span className="worker-stage">
          <Magpie size={72} mood="working" />
        </span>
        <EmptyState>Page empty state: the weekend bird on an 84px stage.</EmptyState>
        <EmptyState variant="inline">Inline empty state: a still weekend bust on a 28px stage.</EmptyState>
      </Level>
      <Level n={2} title="Pica speaks (a still bust facing right, AI-written advice only)">
        <div style={{ display: 'grid', gap: 14, maxWidth: 560, padding: 20, borderRadius: 24, background: 'var(--surface)' }}>
          <MagpieSays>
            Recommended: you would lead a team for the first time, on a stack you already know well. It adds little new
            technology to your CV.
          </MagpieSays>
          <MagpieSays compact tip>They ask for these, and your record doesn’t show them.</MagpieSays>
          <MagpieSays compact>I wrote this from your work journal. Write your own to replace it.</MagpieSays>
          <div style={{ width: 320, padding: '9px 12px', borderRadius: 8, background: 'var(--tip-bg)', color: 'var(--tip-strong)' }}>
            <MagpieSays compact bare>
              Your backend work matches most of what they ask for. Kubernetes is the one thing missing.
            </MagpieSays>
          </div>
        </div>
      </Level>
      <Level n={3} title="Illustration (large, dialogs and docs)">
        <span style={{ background: 'var(--surface)', borderRadius: 24, padding: 24, display: 'grid', justifyItems: 'center', gap: 8 }}>
          <span style={disc(96)}>
            <Magpie size={80} />
          </span>
          <strong style={{ color: 'var(--text-h)' }}>Support dialog: 80px on a 96px stage</strong>
        </span>
        <span style={disc(200)}>
          <Magpie size={176} />
        </span>
      </Level>
    </>
  )
}

function Swatch({ bg, ok, name, round = true }: { bg: string; ok: boolean; name: string; round?: boolean }) {
  return (
    <div style={{ display: 'grid', gap: 6, justifyItems: 'center', width: 120 }}>
      <span style={{ ...disc(96, bg), borderRadius: round ? '50%' : 16, outline: ok ? undefined : '3px solid var(--danger-solid)' }}>
        <Magpie size={84} />
      </span>
      <span style={{ ...label, color: ok ? 'var(--success-fg)' : 'var(--danger-fg)' }}>
        {ok ? 'Yes' : 'No'}: {name}
      </span>
    </div>
  )
}

function Backgrounds() {
  return (
    <>
      <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }}>
        <Swatch ok bg="var(--stage)" name="stage" />
        <Swatch ok bg="var(--stage-warn)" name="stage-warn" />
        <Swatch ok bg="var(--stage-danger)" name="stage-danger" />
      </div>
      <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }}>
        <Swatch ok={false} bg="#4a2c47" name="dark stage" />
        <Swatch ok={false} bg="#16161a" name="ink / black" />
        <Swatch ok={false} bg="var(--accent-fill)" name="accent fill" />
        <Swatch ok={false} bg="#e6e9fc" name="flat pastel" />
        <Swatch ok={false} bg="linear-gradient(135deg,#f6b829,#ec8598,#3a4fc8)" name="other gradient" />
        <Swatch ok={false} bg="radial-gradient(circle,#b7c5ff 28%,transparent 31%) 0 0/8px 8px,#d5ddff" name="pattern" />
        <Swatch ok={false} bg="var(--sun)" name="sun (body)" />
        <Swatch ok={false} bg="#221f41" name="no stage" round={false} />
      </div>
    </>
  )
}

const views: Record<string, () => ReactNode> = { strips: Strips, live: Live, usage: Usage, backgrounds: Backgrounds }
const View = views[view] ?? Strips

createRoot(document.getElementById('root')!).render(
  <div style={page}>
    <View />
  </div>,
)
