import { useRef, useState } from 'react'
import { AlertTriangle, ArrowUpRight, CornerDownLeft, FilePlus2, Link2 } from 'lucide-react'
import { names, time, type Task } from '../../shared/api'
import DiscardTask from './DiscardTask'
import './ClarifyScope.css'

type Props = {
  task: Task
  busy: string
  submit: (action: string, body?: object) => void
  openTask?: (id: number) => void
}

function makeToken() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return 'tok-' + Date.now() + '-' + Math.random().toString(36).slice(2, 10)
}

export default function ClarifyScope({ task: t, busy, submit, openTask }: Props) {
  const info = t.scope_clarification
  const [draftText, setDraftText] = useState('')
  const [localError, setLocalError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const tokenRef = useRef<string>('')
  const lastTextRef = useRef<string>('')

  if (!info) return null
  const hasOrigin = Boolean(info.clarified_from)
  if (!t.forbidden && !hasOrigin) return null

  const locked = Boolean(busy) || submitting
  const canReturn = t.forbidden && t.status === 'draft'

  function handleCreate() {
    const trimmed = draftText.trim()
    if (!trimmed) {
      setLocalError('Введите новую допустимую формулировку заявки.')
      return
    }
    if (locked) return
    setLocalError('')
    setSubmitting(true)
    if (lastTextRef.current !== trimmed || !tokenRef.current) {
      lastTextRef.current = trimmed
      tokenRef.current = makeToken()
    }
    submit('clarify-scope', { text: trimmed, request_token: tokenRef.current })
    // Release local guard if parent finishes or rejects
    setTimeout(() => setSubmitting(false), 600)
  }

  return (
    <div className="clarify-scope">
      {info.clarified_from && (
        <div className="clarify-scope-origin" role="note">
          <div className="clarify-scope-origin-text">
            <Link2 size={15} aria-hidden="true" />
            <span>
              Уточнение запрещённой заявки №{info.clarified_from.id}:{' '}
              <strong>{info.clarified_from.title}</strong>
            </span>
          </div>
          {openTask && (
            <button
              type="button"
              className="clarify-scope-link"
              disabled={locked}
              onClick={() => openTask(info.clarified_from!.id)}
            >
              Открыть №{info.clarified_from.id}
              <ArrowUpRight size={14} aria-hidden="true" />
            </button>
          )}
        </div>
      )}

      {t.forbidden && (
        <section className="clarify-scope-card" aria-label="Ограничения и возврат на уточнение">
          <div className="clarify-scope-head">
            <AlertTriangle size={17} aria-hidden="true" />
            <strong>Ограничение границ правки</strong>
            {info.returned && canReturn && <span className="clarify-scope-badge">Возвращена на уточнение</span>}
          </div>

          <p className="clarify-scope-reason">{info.forbidden_reason}</p>

          <div className="clarify-scope-question">
            <span>Вопрос о допустимой цели</span>
            <p>{info.forbidden_question}</p>
          </div>

          {canReturn && !info.returned && (
            <div className="clarify-scope-actions">
              <button
                type="button"
                className="clarify-scope-primary"
                disabled={locked}
                onClick={() => submit('return-for-clarification', {})}
              >
                <CornerDownLeft size={16} aria-hidden="true" />
                Вернуть на уточнение
              </button>
              <small>
                Исходный текст сохранится дословно и навсегда останется недоступным редактору.
              </small>
            </div>
          )}

          {canReturn && info.returned && (
            <div className="clarify-scope-form">
              <label htmlFor={`clarify-scope-input-${t.id}`}>
                Новая допустимая формулировка от человека
                {info.returned_at && (
                  <span className="clarify-scope-time"> · возврат {time(info.returned_at)}</span>
                )}
              </label>
              <textarea
                id={`clarify-scope-input-${t.id}`}
                rows={3}
                maxLength={4000}
                disabled={locked}
                value={draftText}
                placeholder="Например: На главной странице замените подпись кнопки «Далее» на «Подробнее»"
                onChange={e => {
                  setDraftText(e.target.value)
                  if (localError) setLocalError('')
                }}
              />
              {localError && (
                <div className="clarify-scope-error" role="alert">
                  {localError}
                </div>
              )}
              <div className="clarify-scope-actions">
                <button
                  type="button"
                  className="clarify-scope-primary"
                  disabled={locked || !draftText.trim()}
                  onClick={handleCreate}
                >
                  <FilePlus2 size={16} aria-hidden="true" />
                  Создать уточнённую заявку
                </button>
                <small>
                  Создастся отдельная заявка в этом же проекте и режиме с новой проверкой ограничений.
                </small>
              </div>
            </div>
          )}

          {canReturn && <DiscardTask busy={locked} initialReason={info.forbidden_reason}
            discard={reason => submit('decline', { reason })}/>}

          {info.clarified_tasks.length > 0 && (
            <div className="clarify-scope-children">
              <span>Связанные уточнённые заявки</span>
              <ul>
                {info.clarified_tasks.map(child => (
                  <li key={child.id}>
                    <div className="clarify-scope-child-meta">
                      <strong>№{child.id}</strong> · {child.title}
                      <span className={'state ' + child.status}>
                        {child.forbidden && child.status === 'draft' ? 'Заблокирована' : names[child.status] || child.status}
                      </span>
                    </div>
                    {openTask && (
                      <button
                        type="button"
                        className="clarify-scope-link"
                        disabled={locked}
                        onClick={() => openTask(child.id)}
                      >
                        Перейти
                        <ArrowUpRight size={14} aria-hidden="true" />
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}
    </div>
  )
}
