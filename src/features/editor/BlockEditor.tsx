import { useState } from 'react'
import { Plus, X } from 'lucide-react'
import { blockError, layouts } from '../../shared/blockText'
import { api, type Layout } from '../../shared/api'

type Suggestion = { value: string } | { question: string }
type RowDraft = { a: string; b: string; bold: boolean }

const PAIRED_LAYOUTS: readonly Layout[] = ['table', 'cards', 'faq']
const isPaired = (layout: Layout) => PAIRED_LAYOUTS.includes(layout)

const PLACEHOLDERS: Record<Layout, { title: string; a: string; b?: string; hint: string }> = {
  note: { title: 'Часы работы', a: 'Пн–Пт 9:00–18:00', hint: 'Обычный текстовый блок с заголовком и абзацами.' },
  list: { title: 'Что взять с собой', a: 'Блокнот и ручку', hint: 'Маркированный список пунктов под заголовком.' },
  table: { title: 'Расписание', a: 'Пн–Пт', b: '9:00–18:00', hint: 'Две колонки: название слева, значение справа.' },
  cards: { title: 'Услуги', a: 'Прокат', b: 'Велосипеды и самокаты', hint: 'Сетка карточек с заголовком и описанием.' },
  faq: { title: 'Вопросы и ответы', a: 'Где вход?', b: 'Со стороны парка', hint: 'Раскрывающиеся вопросы и ответы для посетителей.' },
}

function parseDraft(value: string, layout: Layout): { title: string; rows: RowDraft[] } {
  if (!value) return { title: '', rows: [{ a: '', b: '', bold: false }] }
  const [rawTitle = '', ...rawLines] = value.split('\n')
  const paired = isPaired(layout)
  const rows: RowDraft[] = rawLines.length
    ? rawLines.slice(0, 8).map(line => {
        const bold = line.startsWith('* ')
        const text = bold ? line.slice(2) : line
        if (paired) {
          const idx = text.indexOf('|')
          if (idx >= 0) {
            return { a: text.slice(0, idx).trimStart().replace(/\s+$/, ''), b: text.slice(idx + 1).trimStart(), bold }
          }
          return { a: text, b: '', bold }
        }
        return { a: text, b: '', bold }
      })
    : [{ a: '', b: '', bold: false }]
  return { title: rawTitle, rows }
}

function serializeDraft(title: string, rows: RowDraft[], layout: Layout): string {
  const paired = isPaired(layout)
  const cleanTitle = title.replace(/[\r\n]/g, ' ')
  const hasAny = cleanTitle.trim() || rows.some(r => r.a.trim() || (paired && r.b.trim()))
  if (!hasAny) return ''
  const lines = rows.slice(0, 8).map(r => {
    const prefix = r.bold ? '* ' : ''
    const a = r.a.replace(/[\r\n]/g, ' ').replaceAll('|', '')
    if (paired) {
      const b = r.b.replace(/[\r\n]/g, ' ').replaceAll('|', '')
      return `${prefix}${a} | ${b}`
    }
    return `${prefix}${a}`
  })
  return [cleanTitle, ...lines].join('\n')
}

function convertLayoutValue(value: string, from: Layout, to: Layout): string {
  if (!value || from === to) return value
  const { title, rows } = parseDraft(value, from)
  const cleanTitle = title.replaceAll('|', ' — ')
  const fromPaired = isPaired(from)
  const toPaired = isPaired(to)
  const nextRows: RowDraft[] = rows.map(row => {
    if (fromPaired && !toPaired) {
      const joined = [row.a.trim(), row.b.trim()].filter(Boolean).join(' — ')
      return { a: joined, b: '', bold: row.bold }
    }
    if (!fromPaired && toPaired) {
      const parts = row.a.split(/\s*(?:\||—|–|:)\s*/)
      if (parts.length >= 2) {
        return { a: parts[0], b: parts.slice(1).join(' — '), bold: row.bold }
      }
      return { a: row.a, b: '', bold: row.bold }
    }
    return row
  })
  return serializeDraft(cleanTitle, nextRows, to)
}

export function BlockEditor({ taskId, local, value, change, layout, select }: {
  layout: Layout
  select: (layout: Layout) => void
  taskId: number
  local: boolean
  value: string
  change: (value: string) => void
}) {
  const [busy, setBusy] = useState(false)
  const [hint, setHint] = useState<Suggestion>()
  const { title, rows } = parseDraft(value, layout)
  const paired = isPaired(layout)
  const meta = PLACEHOLDERS[layout]
  const error = value ? blockError(value, layout) : ''

  function update(nextTitle: string, nextRows: RowDraft[]) {
    change(serializeDraft(nextTitle, nextRows, layout))
  }

  function handleLayoutChange(nextLayout: Layout) {
    setHint(undefined)
    if (value) {
      change(convertLayoutValue(value, layout, nextLayout))
    }
    select(nextLayout)
  }

  async function suggest() {
    setBusy(true)
    setHint(undefined)
    try {
      setHint(await api<Suggestion>('tasks/' + taskId + '/block-draft', { layout }))
    } catch (err) {
      setHint({ question: err instanceof Error ? err.message : 'Введите текст вручную.' })
    } finally {
      setBusy(false)
    }
  }

  return <div className="pick-details block-editor">
    <label className="block-field">
      <span>Формат блока</span>
      <select disabled={busy} value={layout} onChange={e => handleLayoutChange(e.target.value as Layout)}>
        {Object.entries(layouts).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select>
    </label>
    <p className="block-hint">{meta.hint}</p>

    <label className="block-field">
      <span>Заголовок блока</span>
      <input
        type="text"
        maxLength={80}
        disabled={busy}
        placeholder={meta.title}
        value={title}
        onChange={e => update(e.target.value, rows)}
      />
    </label>

    <div className="block-rows-head">
      <span>{paired ? 'Строки (пары)' : 'Строки блока'}</span>
      <small>{rows.length}/8</small>
    </div>

    <div className="block-rows">
      {rows.map((row, idx) => (
        <div key={idx} className={'block-row' + (paired ? ' is-paired' : '')}>
          <div className="block-row-inputs">
            <input
              type="text"
              maxLength={180}
              disabled={busy}
              aria-label={paired ? `Строка ${idx + 1}: левая часть` : `Строка ${idx + 1}`}
              placeholder={meta.a}
              value={row.a}
              onChange={e => update(title, rows.map((r, i) => i === idx ? { ...r, a: e.target.value } : r))}
            />
            {paired && (
              <input
                type="text"
                maxLength={180}
                disabled={busy}
                aria-label={`Строка ${idx + 1}: правая часть`}
                placeholder={meta.b}
                value={row.b}
                onChange={e => update(title, rows.map((r, i) => i === idx ? { ...r, b: e.target.value } : r))}
              />
            )}
          </div>
          <div className="block-row-actions">
            <button
              type="button"
              className="block-row-btn"
              disabled={busy}
              aria-pressed={row.bold}
              title="Выделить строку жирным"
              onClick={() => update(title, rows.map((r, i) => i === idx ? { ...r, bold: !r.bold } : r))}
            >
              <strong>B</strong>
            </button>
            {rows.length > 1 && (
              <button
                type="button"
                className="block-row-btn"
                disabled={busy}
                aria-label={`Убрать строку ${idx + 1}`}
                title="Убрать строку"
                onClick={() => update(title, rows.filter((_, i) => i !== idx))}
              >
                <X size={13} />
              </button>
            )}
          </div>
        </div>
      ))}
    </div>

    {rows.length < 8 && (
      <button
        type="button"
        className="block-add-row"
        disabled={busy}
        onClick={() => update(title, [...rows, { a: '', b: '', bold: false }])}
      >
        <Plus size={14} />
        <span>Добавить строку</span>
      </button>
    )}

    {error && <p className="block-error" role="alert">{error}</p>}

    {local && <>
      <button type="button" className="pick-locate" disabled={busy} onClick={suggest}>
        {busy ? 'Готовим подсказку…' : 'Предложить текст с ИИ'}
      </button>
      <small>Модель увидит только заявку и сохранённые ответы.</small>
      {hint && <div role="status">
        {'question' in hint ? <p>{hint.question}</p> : <>
          <p style={{ whiteSpace: 'pre-wrap' }}>{hint.value}</p>
          <button type="button" className="pick-locate" onClick={() => { change(hint.value); setHint(undefined) }}>
            {value ? 'Заменить текст подсказкой' : 'Подставить текст'}
          </button>
        </>}
      </div>}
    </>}

    <details className="block-raw-details">
      <summary>Редактировать как текст</summary>
      <textarea
        aria-label="Текст блока"
        rows={5}
        maxLength={800}
        placeholder={paired ? `${meta.title}\n${meta.a} | ${meta.b}` : `${meta.title}\n${meta.a}`}
        value={value}
        onChange={e => change(e.target.value)}
      />
    </details>
  </div>
}
