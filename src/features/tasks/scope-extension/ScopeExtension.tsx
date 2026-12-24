import { useRef, useState } from 'react'
import { Check, Expand, FilePlus2, ShieldAlert, X } from 'lucide-react'
import { api, time, type Task } from '../../../shared/api'
import type { ScopeExtensionCandidatesResponse, ScopeExtensionState } from './types'
import './ScopeExtension.css'

type TaskWithExt = Task & { scope_extension?: ScopeExtensionState }

type Props = {
  task: Task
  busy: string
  submit: (action: string, body?: object) => void
}

function makeToken() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return 'ext-' + Date.now() + '-' + Math.random().toString(36).slice(2, 10)
}

export default function ScopeExtension({ task, busy, submit }: Props) {
  const ext = (task as TaskWithExt).scope_extension
  const [open, setOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [data, setData] = useState<ScopeExtensionCandidatesResponse | null>(null)
  const [selected, setSelected] = useState<string[]>([])
  const [reason, setReason] = useState('')
  const [comment, setComment] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const tokenRef = useRef('')
  const payloadKeyRef = useRef('')

  if (!ext) return null
  if (!ext.eligible && !ext.has_pending && !ext.revision_from) return null

  const locked = Boolean(busy) || loading || submitting

  async function openPicker() {
    if (locked) return
    setOpen(true)
    setLoading(true)
    setLoadError('')
    setSelected([])
    try {
      const res = await api<ScopeExtensionCandidatesResponse>(
        `tasks/${task.id}/scope-extension/candidates`
      )
      setData(res)
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : 'Не удалось загрузить совпадения.')
    } finally {
      setLoading(false)
    }
  }

  function toggleTarget(id: string) {
    setSelected(prev => (prev.includes(id) ? prev.filter(item => item !== id) : [...prev, id]))
  }

  function handleRequest() {
    const trimmed = reason.trim()
    if (!selected.length || trimmed.length < 3 || locked) return
    setSubmitting(true)
    const key = JSON.stringify([selected, trimmed])
    if (payloadKeyRef.current !== key || !tokenRef.current) {
      payloadKeyRef.current = key
      tokenRef.current = makeToken()
    }
    submit('scope-extension/request', {
      targets: selected,
      reason: trimmed,
      request_token: tokenRef.current,
    })
    setOpen(false)
    setTimeout(() => setSubmitting(false), 500)
  }

  function handleDecision(kind: 'approve' | 'cancel') {
    if (!ext?.pending || locked) return
    setSubmitting(true)
    submit(`scope-extension/${kind}`, {
      request_id: ext.pending.request_id,
      comment: comment.trim(),
    })
    setTimeout(() => setSubmitting(false), 500)
  }

  const pending = ext.pending
  const selectedFiles = data
    ? Array.from(new Set(selected.map(id => id.slice(0, id.lastIndexOf('/')))))
    : []
  const addedFilesPreview = data ? selectedFiles.filter(f => !data.old_files.includes(f)) : []
  const finalFilesPreview = data ? Array.from(new Set([...data.old_files, ...selectedFiles])) : []

  return (
    <div className="scope-ext">
      {ext.revision_from && (
        <div className="scope-ext-banner" role="note">
          <FilePlus2 size={16} aria-hidden="true" />
          <span>
            Новая редакция от задачи №{ext.revision_from.id} с расширенным объёмом (причина:{' '}
            <strong>{ext.revision_from.reason}</strong>). Проверьте карточку и подтвердите её заново.
          </span>
        </div>
      )}

      {pending && (
        <section className="scope-ext-card" aria-label="Согласование расширения объёма правки">
          <div className="scope-ext-head">
            <ShieldAlert size={17} aria-hidden="true" />
            <strong>Согласование расширения объёма</strong>
            <span className="scope-ext-badge">Запуск заблокирован до решения</span>
          </div>

          <p className="scope-ext-note">
            Причина: <strong>{pending.reason}</strong> · запрошено {time(pending.requested_at)}
          </p>

          <div className="scope-ext-summary">
            <div className="scope-ext-summary-box">
              <span>Прежние файлы</span>
              <strong>{pending.old_files.join(', ')}</strong>
            </div>
            <div className="scope-ext-summary-box">
              <span>Добавляемые файлы</span>
              <strong>{pending.added_files.length ? pending.added_files.join(', ') : 'Те же файлы'}</strong>
            </div>
            <div className="scope-ext-summary-box">
              <span>Итоговый объём</span>
              <strong>{pending.new_files.join(', ')}</strong>
            </div>
          </div>

          <ul className="scope-ext-list">
            {pending.target_details.map(item => (
              <li key={item.id} className="scope-ext-item">
                <div className="scope-ext-item-body">
                  <div className="scope-ext-item-title">
                    <strong>{item.file}</strong> · {item.label}
                  </div>
                  {item.context && <div className="scope-ext-context">{item.context}</div>}
                </div>
              </li>
            ))}
          </ul>

          <p className="scope-ext-note">
            {ext.creates_new_revision
              ? 'Принятая версия не изменится задним числом: после разрешения откроется связанная новая редакция для отдельного подтверждения.'
              : 'Разрешение само не запускает редактор — после него нужно заново подтвердить обновлённую карточку.'}
          </p>

          <div className="scope-ext-field">
            <label htmlFor={`scope-ext-comment-${task.id}`}>Комментарий к решению (необязательно)</label>
            <input
              id={`scope-ext-comment-${task.id}`}
              maxLength={500}
              disabled={locked}
              value={comment}
              placeholder="Например: согласовано с заказчиком"
              onChange={e => setComment(e.target.value)}
            />
          </div>

          <div className="scope-ext-actions">
            <button
              type="button"
              className="scope-ext-primary"
              disabled={locked}
              onClick={() => handleDecision('approve')}
            >
              <Check size={16} aria-hidden="true" />
              Разрешить расширение
            </button>
            <button
              type="button"
              className="scope-ext-secondary"
              disabled={locked}
              onClick={() => handleDecision('cancel')}
            >
              <X size={16} aria-hidden="true" />
              Отменить расширение
            </button>
          </div>
        </section>
      )}

      {!pending && ext.eligible && !open && (
        <div className="scope-ext-actions">
          <button
            type="button"
            className="scope-ext-secondary"
            disabled={locked}
            onClick={() => void openPicker()}
          >
            <Expand size={15} aria-hidden="true" />
            Расширить объём правки
          </button>
        </div>
      )}

      {!pending && ext.eligible && open && (
        <section className="scope-ext-card" aria-label="Выбор дополнительных мест для расширения">
          <div className="scope-ext-head">
            <Expand size={17} aria-hidden="true" />
            <strong>Запрос расширения на дополнительные места</strong>
          </div>

          {loading && <p className="scope-ext-note">Ищем допустимые совпадения в текущем проекте…</p>}
          {loadError && (
            <div className="scope-ext-error" role="alert">
              {loadError}
            </div>
          )}

          {data && !loading && (
            <>
              <div className="scope-ext-summary">
                <div className="scope-ext-summary-box">
                  <span>Прежние файлы</span>
                  <strong>{data.old_files.join(', ')}</strong>
                </div>
                <div className="scope-ext-summary-box">
                  <span>Добавляемые</span>
                  <strong>{addedFilesPreview.length ? addedFilesPreview.join(', ') : 'Не выбраны'}</strong>
                </div>
                <div className="scope-ext-summary-box">
                  <span>Итоговый объём</span>
                  <strong>{finalFilesPreview.join(', ')}</strong>
                </div>
              </div>

              {data.candidates.length === 0 ? (
                <p className="scope-ext-note">
                  Других совпадающих элементов на страницах этого сайта не найдено.
                </p>
              ) : (
                <>
                  <p className="scope-ext-note">
                    Выберите конкретные совпадения (по умолчанию ничего не отмечено). Доступно ещё мест:{' '}
                    {data.remaining_slots}.
                  </p>
                  <ul className="scope-ext-list">
                    {data.candidates.map(item => (
                      <li key={item.id}>
                        <label className="scope-ext-item">
                          <input
                            type="checkbox"
                            checked={selected.includes(item.id)}
                            disabled={locked}
                            onChange={() => toggleTarget(item.id)}
                          />
                          <div className="scope-ext-item-body">
                            <div className="scope-ext-item-title">
                              <strong>{item.file}</strong> · {item.label}
                              {item.is_new_file && <span className="scope-ext-new-tag">Новый файл</span>}
                            </div>
                            {item.context && <div className="scope-ext-context">{item.context}</div>}
                          </div>
                        </label>
                      </li>
                    ))}
                  </ul>

                  <div className="scope-ext-field">
                    <label htmlFor={`scope-ext-reason-${task.id}`}>Причина расширения *</label>
                    <textarea
                      id={`scope-ext-reason-${task.id}`}
                      rows={2}
                      maxLength={500}
                      disabled={locked}
                      value={reason}
                      placeholder="Например: Заказчик попросил обновить ту же подпись и на второй странице"
                      onChange={e => setReason(e.target.value)}
                    />
                  </div>
                </>
              )}
            </>
          )}

          <div className="scope-ext-actions">
            {data && data.candidates.length > 0 && (
              <button
                type="button"
                className="scope-ext-primary"
                disabled={locked || selected.length === 0 || reason.trim().length < 3}
                onClick={handleRequest}
              >
                <FilePlus2 size={16} aria-hidden="true" />
                Запросить расширение
              </button>
            )}
            <button
              type="button"
              className="scope-ext-secondary"
              disabled={locked}
              onClick={() => setOpen(false)}
            >
              Закрыть
            </button>
          </div>
        </section>
      )}
    </div>
  )
}
