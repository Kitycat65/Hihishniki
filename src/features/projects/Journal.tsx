import { useEffect, useState } from 'react'
import {
  ArrowLeft, ArrowRight, Bot, CheckCircle2, Clock, ExternalLink,
  GitBranch, GitCommitHorizontal, RefreshCw, RotateCcw, Undo2, UserCheck
} from 'lucide-react'
import { api, names, previewUrl, time, type Card, type Site, type Task } from '../../shared/api'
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

type ProjectEvent = {
  id: string
  role: 'admin' | 'ai'
  actor_label: string
  event_type: string
  summary: string
  task_id: number | null
  task_title: string
  task_status: string
  linked_task_id: number | null
  created_at: string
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
  initialTab?: 'tree' | 'events'
  close: () => void
  openTask: (id: number) => void
}

export default function Journal({site, prefix, task, initialTab = 'tree', close, openTask}: Props) {
  const [tab, setTab] = useState<'tree' | 'events'>(initialTab)
  const [entries, setEntries] = useState<ProjectJournalEntry[]>([])
  const [events, setEvents] = useState<ProjectEvent[]>([])
  const [reloadTick, setReloadTick] = useState(0)
  const [loadedKey, setLoadedKey] = useState('')
  const [loadError, setLoadError] = useState('')
  const [treeFilter, setTreeFilter] = useState<'all' | 'accepted' | 'rollbacks'>('all')
  const [roleFilter, setRoleFilter] = useState<'all' | 'admin' | 'ai'>('all')
  const [taskFilter, setTaskFilter] = useState<string>('all')
  const [selectedHash, setSelectedHash] = useState<string>('')
  const [flashHash, setFlashHash] = useState<string>('')
  const [diffState, setDiffState] = useState<{hash: string; data: CommitDiff | null; error: string}>({hash: '', data: null, error: ''})

  const fetchKey = `${site.slug}|${task?.status || ''}|${task?.journal.length || 0}|${reloadTick}`
  const loading = loadedKey !== fetchKey

  function loadAll() {
    setReloadTick(n => n + 1)
  }

  useEffect(() => {
    let active = true
    Promise.all([
      api<ProjectJournalEntry[]>(`projects/${site.slug}/journal`),
      api<ProjectEvent[]>(`projects/${site.slug}/events`),
    ])
      .then(([treeList, eventList]) => {
        if (!active) return
        setLoadError('')
        setEntries(treeList)
        setEvents(eventList)
        if (treeList.length) {
          const latest = treeList[treeList.length - 1]
          setSelectedHash(prev => treeList.some(e => e.commit_hash === prev) ? prev : latest.commit_hash)
        } else {
          setSelectedHash('')
        }
        setLoadedKey(fetchKey)
      })
      .catch(e => {
        if (!active) return
        setLoadError(e instanceof Error ? e.message : 'Не удалось загрузить журнал проекта.')
        setLoadedKey(fetchKey)
      })
    return () => { active = false }
  }, [site.slug, fetchKey])

  useEffect(() => {
    if (!selectedHash) return
    let active = true
    api<CommitDiff>(`projects/${site.slug}/diff/${selectedHash}`)
      .then(data => { if (active) setDiffState({hash: selectedHash, data, error: ''}) })
      .catch(e => {
        if (active) setDiffState({hash: selectedHash, data: null, error: e instanceof Error ? e.message : 'Не удалось загрузить diff.'})
      })
    return () => { active = false }
  }, [site.slug, selectedHash])

  const diffLoading = Boolean(selectedHash && diffState.hash !== selectedHash)
  const diffData = selectedHash && diffState.hash === selectedHash ? diffState.data : null
  const diffError = selectedHash && diffState.hash === selectedHash ? diffState.error : ''

  const versionMap = new Map<string, number>()
  entries.forEach((e, idx) => versionMap.set(e.commit_hash, idx + 1))

  const ordered = entries.slice().reverse()
  const filteredTree = ordered.filter(e => {
    if (treeFilter === 'accepted') return e.event === 'accepted'
    if (treeFilter === 'rollbacks') return e.event === 'rolled_back' || e.event === 'rollback_undone'
    return true
  })

  const taskOptions = Array.from(
    new Map(
      events
        .filter(e => e.task_id !== null)
        .map(e => [e.task_id!, e.task_title || `Задача №${e.task_id}`])
    ).entries()
  ).sort((a, b) => b[0] - a[0])

  const filteredEvents = events.filter(e => {
    if (roleFilter !== 'all' && e.role !== roleFilter) return false
    if (taskFilter !== 'all' && String(e.task_id ?? '') !== taskFilter) return false
    return true
  })

  const adminCount = events.filter(e => e.role === 'admin').length
  const aiCount = events.filter(e => e.role === 'ai').length
  const selectedEntry = entries.find(e => e.commit_hash === selectedHash) || null
  const acceptedCount = entries.filter(e => e.event === 'accepted').length
  const rollbackCount = entries.filter(e => e.event === 'rolled_back' || e.event === 'rollback_undone').length
  const liveUrl = task ? previewUrl(prefix, task.live_preview_url, task) : `${prefix}/preview/live/${site.slug}/index.html`

  function jumpToCommit(hash: string) {
    setTreeFilter('all')
    setSelectedHash(hash)
    setFlashHash(hash)
    setTimeout(() => {
      const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
      document.getElementById('commit-node-' + hash.slice(0, 7))?.scrollIntoView({
        behavior: reduceMotion ? 'instant' : 'smooth', block: 'center'
      })
    }, 30)
    setTimeout(() => setFlashHash(''), 1600)
  }

  return <section className="journal-page" aria-label="Журнал и древо изменений проекта">
    <div className="journal-topbar">
      <div className="journal-topbar-left">
        <button type="button" className="header-button" onClick={close}>
          <ArrowLeft size={15}/>Вернуться к работе
        </button>
        <div className="journal-tabs" role="tablist">
          <button type="button" role="tab" aria-selected={tab === 'tree'} className={tab === 'tree' ? 'active' : ''}
            onClick={() => setTab('tree')}>
            <GitBranch size={15}/>Древо версий
            <span className="journal-badge">{entries.length}</span>
          </button>
          <button type="button" role="tab" aria-selected={tab === 'events'} className={tab === 'events' ? 'active' : ''}
            onClick={() => setTab('events')}>
            <Clock size={15}/>Журнал проекта
            <span className="journal-badge">{events.length}</span>
          </button>
        </div>
      </div>
      <div className="journal-topbar-right">
        <button type="button" className="header-button" onClick={loadAll} disabled={loading}
          aria-label="Обновить" title="Обновить">
          <RefreshCw size={14}/><span className="journal-action-label">Обновить</span>
        </button>
        <a className="header-button" style={{textDecoration: 'none'}} href={liveUrl} target="_blank" rel="noopener noreferrer"
          aria-label="Открыть живой сайт" title="Открыть живой сайт">
          <ExternalLink size={14}/><span className="journal-action-label">Открыть живой сайт</span>
        </a>
      </div>
    </div>

    {tab === 'tree' ? <div className="journal-body">
      <div className="tree-pane">
        <div className="tree-toolbar">
          <div className="tree-stats">
            <span className="tree-stat">Проект: <strong>{site.name}</strong></span>
            <span className="tree-stat">Принято: <strong>{acceptedCount}</strong></span>
            <span className="tree-stat">Откатов: <strong>{rollbackCount}</strong></span>
          </div>
          <div className="tree-filters" role="group" aria-label="Фильтр версий">
            {([['all', 'Все'], ['accepted', 'Принятые'], ['rollbacks', 'Откаты']] as const).map(([key, title]) => (
              <button key={key} type="button" aria-pressed={treeFilter === key} onClick={() => setTreeFilter(key)}>{title}</button>
            ))}
          </div>
        </div>

        {loadError && <div role="alert" className="task-notice notice-warning">{loadError}</div>}
        {loading && !entries.length && <p className="journal-empty">Загружаем древо коммитов проекта…</p>}

        {!loading && <div className="version-tree">
          {filteredTree.map(entry => {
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
                onKeyDown={e => {
                  if (e.target !== e.currentTarget || (e.key !== 'Enter' && e.key !== ' ')) return
                  e.preventDefault()
                  if (!e.repeat) setSelectedHash(entry.commit_hash)
                }}>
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
                  Выберите более раннюю версию в древе, чтобы увидеть отличия от текущего сайта.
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
    </div> : <div className="journal-events-wrap">
      <div className="tree-toolbar">
        <div className="tree-stats">
          <span className="tree-stat">Проект: <strong>{site.name}</strong></span>
          <span className="actor-chip is-admin"><UserCheck size={13}/>Админ: <strong>{adminCount}</strong></span>
          <span className="actor-chip is-ai"><Bot size={13}/>ИИ-агент: <strong>{aiCount}</strong></span>
        </div>
        <div className="events-controls">
          <div className="tree-filters" role="group" aria-label="Фильтр по участнику">
            <button type="button" aria-pressed={roleFilter === 'all'} onClick={() => setRoleFilter('all')}>Все</button>
            <button type="button" className="filter-admin" aria-pressed={roleFilter === 'admin'} onClick={() => setRoleFilter('admin')}>
              <UserCheck size={13}/>Админ
            </button>
            <button type="button" className="filter-ai" aria-pressed={roleFilter === 'ai'} onClick={() => setRoleFilter('ai')}>
              <Bot size={13}/>ИИ-агент
            </button>
          </div>
          {taskOptions.length > 0 && (
            <select className="events-task-select" aria-label="Фильтр по задаче" value={taskFilter}
              onChange={e => setTaskFilter(e.target.value)}>
              <option value="all">Все задачи проекта</option>
              {taskOptions.map(([id, title]) => (
                <option key={id} value={String(id)}>№{id} · {title.slice(0, 48)}</option>
              ))}
            </select>
          )}
        </div>
      </div>

      {loadError && <div role="alert" className="task-notice notice-warning">{loadError}</div>}
      {loading && !events.length && <p className="journal-empty">Загружаем журнал событий проекта…</p>}
      {!loading && !filteredEvents.length && <p className="journal-empty">По выбранным фильтрам событий пока нет.</p>}

      {!loading && filteredEvents.length > 0 && <div className="project-feed">
        {filteredEvents.map(ev => {
          const isAi = ev.role === 'ai'
          return <article key={ev.id} className={`feed-card ${isAi ? 'is-ai' : 'is-admin'}`}>
            <div className={`feed-avatar ${isAi ? 'is-ai' : 'is-admin'}`} aria-hidden="true">
              {isAi ? <Bot size={17}/> : <UserCheck size={17}/>}
            </div>
            <div className="feed-content">
              <div className="feed-head">
                <span className={`actor-chip ${isAi ? 'is-ai' : 'is-admin'}`}>
                  {isAi ? <Bot size={12}/> : <UserCheck size={12}/>}
                  {ev.actor_label}
                </span>
                {ev.task_id !== null && (
                  <button type="button" className="feed-task-pill" onClick={() => openTask(ev.task_id!)}>
                    Задача №{ev.task_id}{ev.task_title ? ` · ${ev.task_title.slice(0, 46)}` : ''}
                    {ev.task_status && names[ev.task_status] ? ` (${names[ev.task_status]})` : ''}
                    <ArrowRight size={12}/>
                  </button>
                )}
                <time className="tree-card-time">{time(ev.created_at)}</time>
              </div>
              <p className="feed-text">{ev.summary}</p>
              {ev.linked_task_id && (
                <button type="button" className="task-jump" style={{marginLeft: 0}} onClick={() => openTask(ev.linked_task_id!)}>
                  Открыть связанную заявку №{ev.linked_task_id}<ArrowRight size={12}/>
                </button>
              )}
            </div>
          </article>
        })}
      </div>}
    </div>}
  </section>
}
