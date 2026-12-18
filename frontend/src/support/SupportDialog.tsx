import { useEffect, useRef, useState } from 'react'
import { Coffee } from 'lucide-react'
import Magpie from '../mascot/Magpie.tsx'
import { closeSupport, loadSupport, useSupport } from './store.ts'
import './support.css'

/**
 * "Buy me a coffee": a voluntary donation prompt, shown once after the first accepted offer and
 * reopened from the menu. Payments aren't wired up yet; the button only says thanks.
 */
export default function SupportDialog() {
  const { open } = useSupport()
  useEffect(() => {
    void loadSupport()
  }, [])
  if (!open) return null
  return <SupportPopup reason={open} />
}

function SupportPopup({ reason }: { reason: 'accepted' | 'menu' }) {
  const ref = useRef<HTMLDialogElement>(null)
  const [thanked, setThanked] = useState(false)

  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) dialog.showModal()
  }, [])

  return (
    <dialog
      ref={ref}
      className="support-dialog"
      aria-labelledby="support-title"
      onClose={closeSupport}
      onClick={(e) => {
        if (e.target === ref.current) closeSupport()
      }}
    >
      {/* An accepted offer is a real win: the magpie hops once when the dialog opens. */}
      <span className="support-stage" aria-hidden="true">
        <Magpie size={80} celebrate={reason === 'accepted'} />
      </span>
      {thanked ? (
        <>
          <h2 id="support-title">Thank you!</h2>
          <p>
            Donations aren’t connected yet, but the thought counts.
            {reason === 'accepted' && ' Good luck in the new role.'}
          </p>
          <div className="support-buttons">
            <button type="button" className="primary" autoFocus onClick={closeSupport}>
              Close
            </button>
          </div>
        </>
      ) : (
        <>
          <h2 id="support-title">{reason === 'accepted' ? 'Congrats on the new role!' : 'Buy me a coffee'}</h2>
          <p>
            Pica is free and open source, built in spare time.
            {reason === 'accepted' ? ' If it helped you land this offer, ' : ' If it has been useful to you, '}
            you can support it with a coffee. Entirely voluntary.
          </p>
          <div className="support-buttons">
            <button type="button" className="secondary" onClick={closeSupport}>
              {reason === 'accepted' ? 'Maybe later' : 'Not now'}
            </button>
            <button type="button" className="primary support-buy" autoFocus onClick={() => setThanked(true)}>
              <Coffee size={16} strokeWidth={2} aria-hidden="true" /> Buy me a coffee
            </button>
          </div>
          {reason === 'accepted' && (
            <p className="support-later muted">You’ll find this under Settings in the menu.</p>
          )}
        </>
      )}
    </dialog>
  )
}
