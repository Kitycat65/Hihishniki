import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { Settings } from 'lucide-react'
import './SiteActionsMenu.css'

export default function SiteActionsMenu({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const toggle = useRef<HTMLButtonElement>(null)
  const panelId = useId()

  useEffect(() => {
    if (!open) return
    function closeOutside(event: Event) {
      if (!root.current?.contains(event.target as Node)) setOpen(false)
    }
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setOpen(false)
        toggle.current?.focus()
      }
    }
    document.addEventListener('pointerdown', closeOutside)
    document.addEventListener('focusin', closeOutside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', closeOutside)
      document.removeEventListener('focusin', closeOutside)
      document.removeEventListener('keydown', escape)
    }
  }, [open])

  return (
    <div className="site-actions-menu" ref={root}>
      <button type="button" className="site-actions-toggle" ref={toggle}
        aria-label="Действия с сайтом" title="Действия с сайтом"
        aria-controls={panelId} aria-expanded={open}
        onClick={() => setOpen(value => !value)}>
        <Settings size={20} aria-hidden="true" />
      </button>
      <div id={panelId} className="site-actions-panel" hidden={!open}
        onClick={event => {
          if ((event.target as Element).closest('a, button:enabled')) {
            setOpen(false)
            toggle.current?.focus()
          }
        }}>
        {children}
      </div>
    </div>
  )
}
