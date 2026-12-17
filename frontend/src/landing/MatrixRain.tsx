import { useEffect, useRef } from 'react'

/** What falls: hex digits and the shell's punctuation, the alphabet of someone running their own server. */
const GLYPHS = '0123456789ABCDEF$#/<>{}[]|;:=~*+-_'
const CELL = 18
const FRAME_MS = 70

/**
 * Columns of characters falling down the ink, faintly, behind the self-host instructions: a nod to
 * the terminal for the people who will open one. Drawn on a transparent canvas that fades its own
 * trails, so the band's ground shows through; falls only while `on`, still for anyone who asks for
 * less motion, and paused while off screen. Turned off, the last frame stays for the CSS to fade out.
 */
export function MatrixRain({ on }: { on: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const canvas = ref.current
    const ctx = canvas?.getContext('2d')
    if (!on || !canvas || !ctx || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    // A fresh start each time it is turned on, not the frame it was left at
    ctx.clearRect(0, 0, canvas.width, canvas.height)

    let drops: number[] = []
    let raf = 0
    let last = 0
    let visible = false

    /**
     * Fits the canvas to the band. The band changes height when another system's steps are shown, so
     * what is already drawn is carried over and the columns keep falling from where they were.
     */
    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      const { width, height } = canvas.getBoundingClientRect()
      const w = Math.round(width * dpr)
      const h = Math.round(height * dpr)
      const columns = Math.ceil(width / CELL)
      if (w === canvas.width && h === canvas.height && drops.length === columns) return

      let snapshot: HTMLCanvasElement | null = null
      if (canvas.width && canvas.height) {
        snapshot = document.createElement('canvas')
        snapshot.width = canvas.width
        snapshot.height = canvas.height
        snapshot.getContext('2d')?.drawImage(canvas, 0, 0)
      }

      canvas.width = w
      canvas.height = h
      if (snapshot) ctx.drawImage(snapshot, 0, 0)
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.font = `600 ${CELL - 4}px ui-monospace, SFMono-Regular, Menlo, monospace`
      ctx.textAlign = 'center'

      const rows = height / CELL
      drops = Array.from({ length: columns }, (_, i) => drops[i] ?? -Math.random() * rows)
    }

    const draw = (now: number) => {
      raf = requestAnimationFrame(draw)
      if (now - last < FRAME_MS) return
      last = now
      const { width, height } = canvas.getBoundingClientRect()

      // Fade what is there a little each frame, leaving a trail behind each head
      ctx.globalCompositeOperation = 'destination-out'
      ctx.fillStyle = 'rgba(0, 0, 0, 0.09)'
      ctx.fillRect(0, 0, width, height)
      ctx.globalCompositeOperation = 'source-over'

      drops.forEach((y, i) => {
        if (y >= 0) {
          const glyph = GLYPHS[Math.floor(Math.random() * GLYPHS.length)]
          ctx.fillStyle = Math.random() < 0.06 ? 'rgba(226, 222, 255, 0.9)' : 'rgba(151, 140, 220, 0.75)'
          ctx.fillText(glyph, i * CELL + CELL / 2, y * CELL + CELL)
        }
        drops[i] = y * CELL > height && Math.random() > 0.97 ? -Math.random() * 20 : y + 1
      })
    }

    const start = () => {
      if (!raf) raf = requestAnimationFrame(draw)
    }
    const stop = () => {
      cancelAnimationFrame(raf)
      raf = 0
    }

    resize()
    const sizer = new ResizeObserver(resize)
    sizer.observe(canvas)
    const watcher = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting
      if (visible) start()
      else stop()
    })
    watcher.observe(canvas)
    const onVisibility = () => (document.hidden ? stop() : visible && start())
    document.addEventListener('visibilitychange', onVisibility)

    return () => {
      stop()
      sizer.disconnect()
      watcher.disconnect()
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [on])

  return <canvas ref={ref} className="landing-rain" aria-hidden="true" />
}
