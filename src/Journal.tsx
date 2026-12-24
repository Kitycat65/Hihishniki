import { useEffect, useState } from 'react'
import {
  ArrowLeft, ArrowRight, CheckCircle2, Clock, ExternalLink, FileCheck2,
  GitBranch, GitCommitHorizontal, History, MessagesSquare, RotateCcw, Undo2, RefreshCw
} from 'lucide-react'
import { api, names, previewUrl, time, type Attempt, type Card, type Site, type Task } from './api'
import './Journal.css'

export type ProjectJournalEntry = {
  task_id: string
  task_numeric_id: number | null
  event: 'accepted' | 'rolled_back' | 'rollback_undone' | string
  label: string
  commit_hash: string
  short_commit: string
  reverted_commit: string | null
  short_target: string
  created_at: string
  is_current: boolean
  source_origin: string
}

type CommitDiff = {
  project_slug: string
  commit_hash: string
  short_commit: string
  head_commit: string
  short_head: string
  is_identical: boolean
  changed_files: string[]
  diff: string
}

export function CardSummary({card}:{card:Card}) {
  const values = [
    ['Название',card.title], ['Страница',card.page], ['Файлы',card.files.join(', ')],
    ...(card.scope_change ? [['Уточнение','Модератор выбрал другую правку']] : []),
    ...(card.anchor ? [['Выбор на сайте',card.anchor.label]] : []),
    ['Задание',card.change], [card.visual?.effect==='block'?'Место и новый блок':card.visual?.effect==='image'?'Место и изображение':card.visual?.effect==='move'?'Элемент и новое место':card.visual?.effect==='content'?'Элемент и новый текст':card.visual?'Элемент и цвет':card.operation==='color'?'Кнопка и фон':'Было → Стало',
      card.before || card.after ? (card.before || '…')+' → '+(card.after || '…') : ''],
    ['Результат',card.expected_result], ['Проверка',card.acceptance_checks.join('\n')],
    ...card.questions.map(q=>[card.question_labels?.[q] || q,card.answers[q] || 'Ожидает ответа'])
  ]
  return <dl className="card-summary">{values.map(([k,v])=>
    <div key={k}><dt>{k}</dt><dd>{v || 'Не заполнено'}</dd></div>)}</dl>
}

type Props = {
  site: Site
  prefix: string
  task?: Task
  initialTab?: 'tree' | 'task'
  close: () => void
  compare: (attempt: Attempt) => void
  openTask: (id: number) => void
}

export default function Journal({site, prefix, task, initialTab = 'tree', close, compare, openTask}: Props) {
  const [tab, setTab] = useState<'tree' | 'task'>(initialTab === 'task' && task ? 'task' : 'tree')
  const [entries, setEntries] = useState<ProjectJournalEntry[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [filter, setFilter] = useState<'all' | 'accepted' | 'rollbacks'>('all')
  const [selectedHash, setSelectedHash] = useState<string>('')
  const [flashHash, setFlashHash] = useState<string>('')
  const [diffData, setDiffData] = useState<CommitDiff | null>(null)
  const [diffLoading, setDiffLoading] = useState(false)
  const [diffError, setDiffError] = useState('')

  function loadTree() {
    setLoading(true)
    setLoadError('')
    api<ProjectJournalEntry[]>(`projects/${site.slug}/journal`)
      .then(list => {
        setEntries(list)
        if (list.length) {
          const latest = list[list.length - 1]
          setSelectedHash(prev => list.some(e => e.commit_hash === prev) ? prev : latest.commit_hash)
        } else {
          setSelectedHash('')
        }
      })
      .catch(e => setLoadError(e instanceof Error ? e.message : 'Не удалось загрузить историю версий.'))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    loadTree()
  }, [site.slug, task?.status, task?.journal.length])

  useEffect(() => {
    if (!selectedHash) {
      setDiffData(null)
      setDiffError('')
      return
    }
    let active = true
    setDiffLoading(true)
    setDiffError('')
    api<CommitDiff>(`projects/${site.slug}/diff/${selectedHash}`)
      .then(data => { if (active) setDiffData(data) })
      .catch(e => { if (active) setDiffError(e instanceof Error ? e.message : 'Не удалось загрузить diff.') })
      .finally(() => { if (active) setDiffLoading(false) })
    return () => { active = false }
  }, [site.slug, selectedHash])

  const versionMap = new Map<string, number>()
  entries.forEach((e, idx) => versionMap.set(e.commit_hash, idx + 1))

  const ordered = entries.slice().reverse()
  const filtered = ordered.filter(e => {
    if (filter === 'accepted') return e.event === 'accepted'
    if (filter === 'rollbacks') return e.event === 'rolled_back' || e.event === 'rollback_undone'
    return true
  })
  const selectedEntry = entries.find(e => e.commit_hash === selectedHash) || null
  const acceptedCount = entries.filter(e => e.event === 'accepted').length
  const rollbackCount = entries.filter(e => e.event === 'rolled_back' || e.event === 'rollback_undone').length
  const liveUrl = task ? previewUrl(prefix, task.live_preview_url, task) : `${prefix}/preview/live/${site.slug}/index.html`

  function jumpToCommit(hash: string) {
    setFilter('all')
    setSelectedHash(hash)
    setFlashHash(hash)
    setTimeout(() => {
      document.getElementById('commit-node-' + hash.slice(0, 7))?.scrollIntoView({behavior: 'smooth', block: 'center'})
    }, 30)
    setTimeout(() => setFlashHash(''), 1600)
  }

  return <section className="journal-page" aria-label="Журнал и древо изменений">
    <div className="journal-topbar">
      <div className="journal-topbar-left">
        <button type="button" className="header-button" onClick={close}>
          <ArrowLeft size={15}/>Вернуться к работе
        </button>
        <div className="journal-tabs" role="tablist">
          <button type="button" role="tab" aria-selected={tab === 'tree'} className={tab === 'tree' ? 'active' : ''}
            onClick={() => setTab('tree')}>
            <GitBranch size={15}/>Древо изменений сайта
            <span className="journal-badge">{entries.length}</span>
          </button>
          {task && <button type="button" role="tab" aria-selected={tab === 'task'} className={tab === 'task' ? 'active' : ''}
            onClick={() => setTab('task')}>
            <Clock size={15}/>Журнал задачи №{task.id}
            <span className="journal-badge">{task.journal.length}</span>
          </button>}
        </div>
      </div>
      <div className="journal-topbar-right">
        {tab === 'tree' && <button type="button" className="header-button" onClick={loadTree} disabled={loading}>
          <RefreshCw size={14}/>Обновить
        </button>}
        <a className="header-button" style={{textDecoration: 'none'}} href={liveUrl} target="_blank" rel="noopener noreferrer">
          <ExternalLink size={14}/>Открыть живой сайт
        </a>
      </div>
    </div>

    {tab === 'tree' ? <div className="journal-body">
      <div className="tree-pane">
        <div className="tree-toolbar">
          <div className="tree-stats">
            <span className="tree-stat">Сайт: <strong>{site.name}</strong></span>
            <span className="tree-stat">Принято: <strong>{acceptedCount}</strong></span>
            <span className="tree-stat">Откатов: <strong>{rollbackCount}</strong></span>
          </div>
          <div className="tree-filters" role="group" aria-label="Фильтр версий">
            {([['all', 'Все'], ['accepted', 'Принятые'], ['rollbacks', 'Откаты']] as const).map(([key, title]) => (
              <button key={key} type="button" aria-pressed={filter === key} onClick={() => setFilter(key)}>{title}</button>
            ))}
          </div>
        </div>

        {loadError && <div role="alert" className="task-notice notice-warning">{loadError}</div>}
        {loading && !entries.length && <p className="journal-empty">Загружаем древо коммитов проекта…</p>}

        {!loading && <div className="version-tree">
          {filtered.map(entry => {
            const ver = versionMap.get(entry.commit_hash) || 0
            const targetVer = entry.reverted_commit ? versionMap.get(entry.reverted_commit) : undefined
            const isSelected = selectedHash === entry.commit_hash
            const isFlash = flashHash === entry.commit_hash
            const statusClass = entry.event === 'accepted' ? 'accepted'
              : entry.event === 'rolled_back' ? 'rolled_back' : 'confirmed'
            return <div key={entry.commit_hash} id={'commit-node-' + entry.short_commit} className="tree-node-wrap">
              <span className={`tree-dot is-${entry.event} ${entry.is_current ? 'is-head' : ''}`}/>
              <div role="button" tabIndex={0}
                className={`tree-card ${isSelected ? 'selected' : ''} ${isFlash ? 'flash' : ''}`}
                onClick={() => setSelectedHash(entry.commit_hash)}
                onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setSelectedHash(entry.commit_hash) } }}>
                <div className="tree-card-top">
                  <span className="version-pill">v{ver}</span>
                  <span className="commit-hash">#{entry.short_commit}</span>
                  <span className={'state ' + statusClass}>{entry.label}</span>
                  {entry.is_current && <span className="head-pill">ТЕКУЩАЯ · HEAD</span>}
                  <time className="tree-card-time">{time(entry.created_at)}</time>
                </div>
                <div className="tree-card-title">{entry.source_origin}</div>
                <div className="tree-card-meta">
                  {entry.reverted_commit && (
                    <button type="button" className="branch-link" onClick={e => {
                      e.stopPropagation()
                      jumpToCommit(entry.reverted_commit!)
                    }}>
                      {entry.event === 'rolled_back' ? <Undo2 size={12}/> : <RotateCcw size={12}/>}
                      {entry.event === 'rolled_back' ? 'Откат версии' : 'Возврат версии'}{' '}
                      {targetVer ? `v${targetVer}` : ''} (#{entry.short_target})
                    </button>
                  )}
                  {entry.task_numeric_id !== null && (
                    <button type="button" className="task-jump" onClick={e => {
                      e.stopPropagation()
                      openTask(entry.task_numeric_id!)
                    }}>
                      Задача №{entry.task_numeric_id}<ArrowRight size={12}/>
                    </button>
                  )}
                </div>
              </div>
            </div>
          })}

          <div className="tree-node-wrap">
            <span className={`tree-dot ${entries.length === 0 ? 'is-head' : ''}`}/>
            <div className="tree-card is-root">
              <div className="tree-card-top">
                <span className="version-pill">v0</span>
                <span className="state draft">Базовая версия</span>
                {entries.length === 0 && <span className="head-pill">ТЕКУЩАЯ · HEAD</span>}
              </div>
              <div className="tree-card-title">Исходное состояние сайта «{site.name}»</div>
              {entries.length === 0 && <small style={{color: 'var(--theme-text-muted, #a89683)'}}>Принятые правки и откаты появятся здесь в виде древа версий.</small>}
            </div>
          </div>
        </div>}
      </div>

      <div className="inspector-pane">
        {selectedEntry ? <div className="inspector-card">
          <div className="inspector-head">
            <div>
              <h3>
                <GitCommitHorizontal size={16} style={{verticalAlign: '-3px', marginRight: 6, color: 'var(--theme-accent, #ffa239)'}}/>
                Версия v{versionMap.get(selectedEntry.commit_hash)} · #{selectedEntry.short_commit}
              </h3>
              <small style={{color: 'var(--theme-text-muted, #b8a590)'}}>{selectedEntry.source_origin} · {time(selectedEntry.created_at)}</small>
            </div>
            <div className="buttons" style={{marginTop: 0}}>
              {selectedEntry.task_numeric_id !== null && (
                <button type="button" className="header-button" onClick={() => openTask(selectedEntry.task_numeric_id!)}>
                  Открыть задачу №{selectedEntry.task_numeric_id}<ArrowRight size={14}/>
                </button>
              )}
            </div>
          </div>

          {diffLoading && <p className="journal-empty">Сравниваем выбранную версию с текущим состоянием сайта…</p>}
          {diffError && <div role="alert" className="task-notice notice-warning">{diffError}</div>}

          {!diffLoading && diffData && (diffData.is_identical ? (
            <div className="diff-identical">
              <CheckCircle2 size={18}/>
              <div>
                <strong>Это текущая рабочая версия сайта (HEAD #{diffData.short_head}).</strong>
                <div style={{fontSize: 12, opacity: 0.9, marginTop: 2}}>
                  Выберите более раннюю версию слева, чтобы увидеть точный diff отличий от текущего сайта.
                </div>
              </div>
            </div>
          ) : <>
            <div className="inspector-files">
              <span style={{fontSize: 12, color: 'var(--theme-text-muted, #b7a38e)'}}>Изменения относительно HEAD (#{diffData.short_head}):</span>
              {diffData.changed_files.map(file => <span key={file} className="inspector-file-pill">{file}</span>)}
            </div>
            <div className="diff-box" aria-label="Отличия выбранной версии от текущей">
              {diffData.diff.split('\n').map((line, i) => {
                const cls = line.startsWith('diff --git') || line.startsWith('--- ') || line.startsWith('+++ ') ? 'is-file'
                  : line.startsWith('@@') ? 'is-hunk'
                  : line.startsWith('+') ? 'is-add'
                  : line.startsWith('-') ? 'is-del' : ''
                return <div key={i} className={'diff-line ' + cls}>{line || ' '}</div>
              })}
            </div>
          </>)}
        </div> : <div className="journal-empty">
          Пока нет принятых версий в Git-истории сайта. Как только примете первую правку, здесь появятся узлы древа и сравнение с текущей версией.
        </div>}
      </div>
    </div> : task ? <div className="journal-body">
      <div className="tree-pane">
        <div className="tree-toolbar">
          <div className="tree-stats">
            <span className="tree-stat">Задача <strong>№{task.id}</strong></span>
            <span className={'state ' + task.status}>{names[task.status]}</span>
          </div>
          <small style={{color: 'var(--theme-text-muted, #9e8c79)'}}>{Intl.DateTimeFormat().resolvedOptions().timeZone}</small>
        </div>

        <div className="inspector-card" style={{marginBottom: 16}}>
          <h3 style={{margin: 0, fontSize: 14, color: 'var(--theme-accent, #ffd196)', display: 'flex', alignItems: 'center', gap: 7}}>
            <MessagesSquare size={15}/>Исходное сообщение {task.source_message_id}
          </h3>
          <small style={{color: 'var(--theme-text-muted, #9e8c79)'}}>{time(task.created_at)}</small>
          <p style={{margin: 0, whiteSpace: 'pre-wrap'}}>{task.source_message}</p>
        </div>

        <h3 style={{margin: '0 0 12px', fontSize: 14, color: 'var(--theme-accent, #ffd196)', display: 'flex', alignItems: 'center', gap: 7}}>
          <Clock size={15}/>Хронология событий ({task.journal.length})
        </h3>
        <div className="task-timeline">
          {task.journal.slice().reverse().map(e => <div key={e.id} className="timeline-step">
            <time>{time(e.at)}</time>
            <p>{e.text}</p>
            {e.linked_task_id && (
              <button type="button" className="task-jump" style={{marginLeft: 0}} onClick={() => openTask(e.linked_task_id!)}>
                Открыть связанную заявку №{e.linked_task_id}<ArrowRight size={12}/>
              </button>
            )}
          </div>)}
        </div>
      </div>

      <div className="inspector-pane">
        <div className="inspector-card" style={{marginBottom: 16}}>
          <div className="row-between">
            <h3 style={{margin: 0, fontSize: 14, color: 'var(--theme-accent, #ffd196)', display: 'flex', alignItems: 'center', gap: 7}}>
              <History size={15}/>Попытки агента ({task.attempts.length})
            </h3>
          </div>
          {!task.attempts.length && <p style={{margin: 0, color: 'var(--theme-text-muted, #a89683)', fontSize: 13}}>Агент ещё не запускался по этой задаче.</p>}
          {task.attempts.map(a => <article key={a.id} style={{borderTop: '1px solid var(--theme-border, #2f251b)', paddingTop: 12}}>
            <div className="row-between">
              <strong>Попытка №{a.number}</strong>
              <span className={'state ' + a.decision}>{names[a.decision] || a.decision}</span>
            </div>
            <div className="meta">{names[a.mode] || a.mode}{a.version ? ' · Карточка №' + a.version : ''} · {time(a.started_at)}</div>
            <p style={{margin: '6px 0'}}>{a.summary}</p>
            {a.comment && <blockquote>{a.comment}</blockquote>}
            {a.file_diffs.length > 0 && <button className="header-button" onClick={() => compare(a)}>Сравнить код №{a.number}</button>}
          </article>)}
        </div>

        <div className="inspector-card">
          <h3 style={{margin: 0, fontSize: 14, color: 'var(--theme-accent, #ffd196)', display: 'flex', alignItems: 'center', gap: 7}}>
            <FileCheck2 size={15}/>Карточка задачи и версии ({task.versions.length})
          </h3>
          <CardSummary card={task}/>
          {task.versions.length > 0 && <div className="versions">
            {task.versions.map((v, i) => <details key={i}>
              <summary>Версия №{i + 1} · {v.confirmed ? 'Подтверждена' : 'Черновик'} · {time(v.at)}</summary>
              <CardSummary card={v.card}/>
            </details>)}
          </div>}
        </div>
      </div>
    </div> : null}
  </section>
}
