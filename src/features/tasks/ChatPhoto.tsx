import { useEffect, useRef } from 'react'
import { X } from 'lucide-react'
import { pagePath } from '../../shared/api'
import type { usePastedPhoto } from '../../shared/hooks/usePastedPhoto'
import './ChatPhoto.css'

function DraftThumbnail({file}: {file: File}) {
  const thumbnail = useRef<HTMLImageElement>(null)
  useEffect(() => {
    const reader = new FileReader()
    reader.onload = () => {
      if (thumbnail.current && typeof reader.result === 'string')thumbnail.current.src = reader.result
    }
    reader.readAsDataURL(file)
    return () => {
      if (reader.readyState === FileReader.LOADING)reader.abort()
    }
  }, [file])
  return <img ref={thumbnail} alt="Фото для отправки"/>
}

export function PastedPhoto({draft, disabled}: {draft: ReturnType<typeof usePastedPhoto>; disabled: boolean}) {
  return <>{draft.file && <div className="chat-photo-draft">
    <div className="chat-photo-thumbnail">
      <DraftThumbnail file={draft.file}/>
      <button type="button" disabled={disabled} onClick={draft.remove} aria-label="Убрать фото"><X size={14}/></button>
    </div>
    <small>Укажите место для фото сейчас или следующим сообщением.</small>
  </div>}
  {draft.error && <small className="chat-photo-error" role="alert">{draft.error}</small>}</>
}

export function ChatPhoto({base, path}: {base: string; path?: string | null}) {
  if (!path) return null
  const url = base + pagePath(path)
  return <a className="chat-photo" href={url} target="_blank" rel="noopener noreferrer" aria-label="Открыть прикреплённое фото">
    <img src={url} alt="Прикреплённое фото" loading="lazy"/>
  </a>
}
