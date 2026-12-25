import { useId, useState } from 'react'
import { X } from 'lucide-react'
import './DiscardTask.css'

type Props = {
  busy: boolean
  initialReason?: string
  discard: (reason: string) => void
}

export default function DiscardTask({busy, initialReason = '', discard}: Props) {
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState(initialReason)
  const id = useId()
  const trimmed = reason.trim()
  const invalid = trimmed.length < 3 || trimmed.length > 1500

  return <div className="task-discard">
    <button type="button" className="header-button task-discard-button" disabled={busy}
      aria-expanded={open} aria-controls={open ? id : undefined} onClick={() => setOpen(!open)}>
      <X size={15} aria-hidden="true"/>Забраковать
    </button>
    {open && <form id={id} className="task-discard-form" onSubmit={event => {
      event.preventDefault()
      if (!busy && !invalid) discard(trimmed)
    }}>
      <label htmlFor={id + '-reason'}>Причина отмены заявки</label>
      <textarea id={id + '-reason'} rows={2} maxLength={1500} disabled={busy}
        value={reason} onChange={event => setReason(event.target.value)} />
      <div className="buttons">
        <button type="submit" className="header-button task-discard-button" disabled={busy || invalid}>
          Подтвердить отмену
        </button>
        <button type="button" className="header-button" disabled={busy} onClick={() => setOpen(false)}>
          Назад
        </button>
      </div>
    </form>}
  </div>
}
