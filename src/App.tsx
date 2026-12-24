import { useState, useEffect, useLayoutEffect, useRef } from 'react'
import { flushSync } from 'react-dom'
import { loadHome, uploadSite, ZipEncodingRequired, type ZipEncoding } from './shared/api'
import ProjectPanel from './features/projects/ProjectPanel'
import { ChartColumn, Menu } from 'lucide-react'
import SiteFolders from './features/projects/SiteFolders'
import SiteActionsMenu from './features/projects/SiteActionsMenu'
import { Plus, SendHorizontal, MessageSquare, Bot, Eye, Clock, Undo2, LoaderCircle, X, Mic, Square, ExternalLink, GitBranch, Moon, Sun, Archive, ArchiveRestore, ChevronDown, ClipboardCheck } from 'lucide-react'
import { useDictation } from './shared/hooks/useDictation'
import logo from './assets/logo_01.png'
import { api, names, previewUrl, type Home, type Item, type Task, type Review, type Undo } from './shared/api'
import Journal from './features/projects/Journal'
import TaskBoard from './features/tasks/TaskBoard'
import { PastedPhoto } from './features/tasks/ChatPhoto'
import { uploadChatPhoto, usePastedPhoto } from './shared/hooks/usePastedPhoto'
import Result, { Window, type Comparison } from './features/review/Result'
import './styles/app.css'
import './styles/integration.css'
import './features/editor/VisualPicker.css'

function ChatRow({chat, current, locked, archived = false, open, changeArchive}: {
  chat: Item
  current: boolean
  locked: boolean
  archived?: boolean
  open: (id: number) => void
  changeArchive: (id: number, archived: boolean) => void
}) {
  const action = archived ? 'Вернуть из архива' : 'Убрать в архив'
  return <div className="chat-row">
    <button type="button" className={'chat-item '+(current?'active':'')} title={chat.title}
      disabled={locked} aria-current={current?'page':undefined} onClick={()=>open(chat.id)}>
      <MessageSquare size={15}/>
      <span className="chat-title">{chat.title}<small>№{chat.id} · {names[chat.status]}</small></span>
    </button>
    <button type="button" className="chat-archive-action" disabled={locked}
      title={action} aria-label={action+' чат №'+chat.id+': '+chat.title} onClick={()=>changeArchive(chat.id,!archived)}>
      {archived ? <ArchiveRestore size={16} aria-hidden="true"/> : <Archive size={16} aria-hidden="true"/>}
    </button>
  </div>
}

function GrowingTextarea(
  props: React.ComponentPropsWithoutRef<'textarea'>
) {
  const field = useRef<HTMLTextAreaElement>(null)
  const measure = useRef<HTMLTextAreaElement>(null)

  useLayoutEffect(() => {
    const area = field.current!
    const copy = measure.current!

    const fit = () => {
      area.style.height = copy.scrollHeight + 'px'
    }

    fit()

    const observer = new ResizeObserver(fit)
    observer.observe(copy)

    return () => observer.disconnect()
  }, [props.value])

  return (
    <div className="draft-field">
      <textarea {...props} ref={field} />

      <textarea
        ref={measure}
        className="chat-textarea draft-measure"
        rows={1}
        value={props.value}
        readOnly
        aria-hidden="true"
        tabIndex={-1}
      />
    </div>
  )
}

function Landing({home,busy,create}:{
  home: Home
  busy: boolean
  create: (text: string, mode: 'free' | 'strict', photo?: File, acceptanceChecks?: string[]) => void
}) {
  const [input,setInput]=useState('')
  const [criteria,setCriteria]=useState('')
  const [chosen,setChosen]=useState('')
  const [voiceOpen,setVoiceOpen]=useState(false)
  const voice=useDictation(busy,input,text=>{setInput(text);setChosen('')})
  const blocked=busy || voice.active
  const photo=usePastedPhoto()
  const [requestMode, setRequestMode] = useState<'free' | 'strict'>(
    () => localStorage.getItem('request-mode') === 'free'
      ? 'free'
      : 'strict'
  )

  function changeRequestMode(mode: 'free' | 'strict') {
    setRequestMode(mode)
    localStorage.setItem('request-mode', mode)
  }
  const criteriaList = criteria.split(/\r?\n/).map(s=>s.trim()).filter(Boolean)
  const strictCriteriaMissing = requestMode === 'strict' && criteriaList.length === 0
  const canSend = !blocked && (!!input.trim() || !!photo.file) && !strictCriteriaMissing
  function send() {
    if(canSend){
      create(input,requestMode,photo.file,requestMode==='strict'?criteriaList:undefined)
    }else if(strictCriteriaMissing && (input.trim() || photo.file)){
      document.getElementById('strict-criteria-input')?.focus()
    }
  }
  return <div className="workspace site-enter">
    <section className="chat-panel welcome">
      <button
  type="button"
  className="welcome-logo"
  aria-label="Подбросить логотип Хихишники"
  onClick={e => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return

    const button = e.currentTarget

    if (button.getAnimations().some(a => a.id === 'logo-jump')) return

    button.animate([
          {
            transform: 'translateY(0) scale(1)',
            easing: 'ease-in-out'
          },

          // Сжимается перед прыжком
          {
            transform: 'translateY(8px) scale(1.12, .80)',
            offset: .16,
            easing: 'ease-in'
          },

          // Вытягивается при взлёте
          {
            transform: 'translateY(-7px) scale(.93, 1.10)',
            offset: .26,
            easing: 'cubic-bezier(.2,.7,.5,1)'
          },

          // Верхняя точка прыжка
          {
            transform: 'translateY(-25px) scale(1)',
            offset: .46,
            easing: 'ease-in'
          },

          // Падает вниз
          {
            transform: 'translateY(-4px) scale(.96, 1.07)',
            offset: .66,
            easing: 'ease-out'
          },

          // Сминается при приземлении
          {
            transform: 'translateY(9px) scale(1.15, .77)',
            offset: .74,
            easing: 'ease-out'
          },

          // Небольшой отскок
          {
            transform: 'translateY(-4px) scale(.98, 1.04)',
            offset: .86,
            easing: 'ease-in-out'
          },

          // Последнее лёгкое сжатие
          {
            transform: 'translateY(1px) scale(1.03, .97)',
            offset: .94,
            easing: 'ease-out'
          },

          // Возвращение в исходное состояние
          {
            transform: 'translateY(0) scale(1)'
          }

        ], {
          id: 'logo-jump',
          duration: 720
        })
      }}
    >
      <img src={logo} alt="Хихишники" draggable={false} />
    </button>
      <div className="compose">
        <h2>Что нужно изменить на сайте?</h2>
        <div className="request-mode-container">
          <div
            className="request-mode-switch"
            role="group"
            aria-label="Режим обработки заявки"
          >
            <button
              type="button"
              className={requestMode === 'free' ? 'active' : ''}
              aria-pressed={requestMode === 'free'}
              disabled={busy}
              onClick={() => changeRequestMode('free')}
            >
              <Bot size={17} />
              Свободный
            </button>

            <button
              type="button"
              className={requestMode === 'strict' ? 'active' : ''}
              aria-pressed={requestMode === 'strict'}
              disabled={busy}
              onClick={() => changeRequestMode('strict')}
            >
              <MessageSquare size={17} />
              Строгий
            </button>
          </div>

          <p className="request-mode-description" aria-live="polite">
            <span aria-hidden={requestMode !== 'free'}>
              {home.mode === 'test'
                ? 'Диалог без ИИ. Используем правила сервиса.'
                : 'Уточнитель Qwen получит текст разговора без файлов сайта. Карточку заполним по ходу диалога.'}
            </span>

            <span aria-hidden={requestMode !== 'strict'}>
              Сформулируйте конкретную задачу или выберите готовый пример.
            </span>
          </p>
        </div>
        <div className="chat-input">
          <GrowingTextarea className="chat-textarea" placeholder="Напишите пожелание заказчика или надиктуйте голосом" aria-label="Исходное сообщение"
            rows={3} maxLength={4000} value={voice.preview || input} disabled={busy} readOnly={voice.active}
            onChange={e=>{setInput(e.target.value);setChosen('')}}
            onPaste={blocked ? undefined : photo.paste}
            onKeyDown={e=>{
              if(e.key==='Enter' && !e.shiftKey && !e.nativeEvent.isComposing){
                e.preventDefault()
                send()
              }
            }}/>
          <PastedPhoto draft={photo} disabled={blocked}/>
          {requestMode === 'strict' && (
            <div className={'strict-criteria' + (strictCriteriaMissing && input.trim() ? ' is-missing' : '')}>
              <div className="strict-criteria-head">
                <label className="strict-criteria-label" htmlFor="strict-criteria-input">
                  <ClipboardCheck size={14} aria-hidden="true"/>
                  <span>Критерии проверки</span>
                  <span className="card-required-mark" aria-hidden="true">*</span>
                </label>
                <span className={'card-chip ' + (criteriaList.length > 0 ? 'card-chip-ready' : 'card-chip-warn')}>
                  {criteriaList.length > 0 ? `Заполнено · ${criteriaList.length}` : 'Обязательно'}
                </span>
              </div>
              <textarea
                id="strict-criteria-input"
                className="strict-criteria-input"
                rows={2}
                maxLength={1500}
                required
                aria-required="true"
                disabled={busy}
                value={criteria}
                placeholder="Как проверить результат? По одному критерию на строку, например: На каждой карточке кнопка «Перейти»; ссылки сохранены"
                onChange={e => setCriteria(e.target.value)}
                onKeyDown={e => {
                  if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !e.nativeEvent.isComposing) {
                    e.preventDefault()
                    send()
                  }
                }}
              />
              <div className="strict-criteria-foot">
                <span className={strictCriteriaMissing && input.trim() ? 'strict-criteria-warn' : ''}>
                  {strictCriteriaMissing
                    ? 'Без заполнения «Критериев проверки» отправка в строгом режиме заблокирована.'
                    : 'Каждый критерий попадёт в карточку ТЗ и чек-лист приёмки.'}
                </span>
                {strictCriteriaMissing && (
                  <button
                    type="button"
                    className="strict-criteria-preset"
                    disabled={busy}
                    onClick={() => setCriteria('Результат соответствует ТЗ; соседние элементы и ссылки сохранены.')}
                  >
                    + Базовый критерий
                  </button>
                )}
              </div>
            </div>
          )}
          <div className="chat-toolbar">
            {home.messages.length>0 && <span>Примеры</span>}
            <div className="examples">{home.messages.map(m=><button key={m.id}
              className={'tool-button '+(chosen===m.id?'selected':'')} disabled={blocked} title={m.text}
              onClick={()=>{setInput(m.text);setChosen(m.id)}}>{m.id}</button>)}</div>
            <button
              type="button"
              className={'tool-button '+(voiceOpen?'selected':'')}
              data-listening={voice.phase === 'listening'}
              aria-label={voice.active?'Отменить диктовку':'Голосовой ввод'}
              aria-expanded={voiceOpen}
              title={voice.active?'Отменить диктовку':'Голосовой ввод'}
              disabled={busy}
              onClick={()=>{
                voice.cancel()
                setVoiceOpen(!voiceOpen)
              }}
            >
              {voice.active && voice.phase !== 'listening'
                ? <X size={16}/>
                : <Mic size={16}/>
              }
            </button>
            <button className="send-button" aria-label="Создать карточку"
              title={strictCriteriaMissing ? 'Заполните обязательную секцию «Критерии проверки»' : 'Создать карточку'}
              disabled={!canSend} onClick={send}><SendHorizontal size={18}/></button>
          </div>
          {voiceOpen && <div className="voice-panel">
            <span role="status">{!voice.supported
              ? 'Браузер не поддерживает голосовой ввод. Поставьте курсор в поле и включите системную диктовку.'
              : voice.phase==='starting' ? 'Ждём доступа к микрофону…'
              : voice.phase==='listening' ? 'Слушаю по-русски… Esc — отменить'
              : voice.phase==='stopping' ? 'Завершаем диктовку…'
              : voice.message || 'Речь распознаёт браузер. Он может отправлять звук на свой сервер.'}</span>
            {voice.supported && (voice.active
              ? <button className="tool-button selected" disabled={voice.phase!=='listening'} onClick={voice.stop}>
                  <Square size={13} fill="currentColor"/>Остановить</button>
              : <button className="tool-button" disabled={busy} onClick={voice.start}>
                  <Mic size={15}/>Начать диктовку</button>)}
          </div>}
        </div>
        <small>Сначала вы проверите карточку. Агент получит задание только после подтверждения.</small>
      </div>
    </section>
  </div>
}

export default function App() {
  const [theme, setTheme] = useState(() => {
    try {
      return localStorage.getItem('cabinet-theme') === 'light' ? 'light' : 'dark'
    } catch {
      return 'dark'
    }
  })

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme
    try {
      localStorage.setItem('cabinet-theme', theme)
    } catch {
      // The switch still works for this page when browser storage is unavailable.
    }
  }, [theme])

  const [home,setHome]=useState<Home>()
  const [task,setTask]=useState<Task>()
  const [archiveOpen,setArchiveOpen]=useState(false)
  const [busy,setBusy]=useState('')
  const [error,setError]=useState('')
  const [overview,setOverview]=useState(false)
  const [journalTab,setJournalTab]=useState<'tree'|'events'|null>(null)
  const [modal,setModal]=useState<Comparison>()
  const [expanded,setExpanded]=useState<number>()
  const [reset,setReset]=useState(0)
  const [note,setNote]=useState('')
  const drawer = useRef<HTMLDialogElement>(null)
  const [mobile, setMobile] = useState(() => window.matchMedia('(max-width: 480px)').matches)

  useEffect(() => {
    const screen = window.matchMedia('(max-width: 480px)')
    const update = () => {
      if (!screen.matches) drawer.current?.close()
      setMobile(screen.matches)
    }
    screen.addEventListener('change', update)
    update()
    return () => screen.removeEventListener('change', update)
  }, [])
  const locked=!!busy
  const archivedChats=home?.archived_tasks || []
  const path='tasks/'+task?.id
  const last=task?.attempts.at(-1)
  const journal=(tab:'tree'|'events'='events')=>{setError('');setModal(undefined);setOverview(false);setJournalTab(tab)}
  const close=()=>{setOverview(false);setError('');setModal(undefined)}
  const show=(next?:Task)=>{
    setTask(next)
    if(next && archivedChats.some(chat=>chat.id===next.id))setArchiveOpen(true)
    setJournalTab(null)
    if(next)sessionStorage.setItem('task:'+home?.mode,String(next.id))
    else sessionStorage.removeItem('task:'+home?.mode)
    setNote('')
    close()
  }

  useEffect(()=>{
    let active=true
    async function init(){
      const h=await loadHome()
      const id=Number(sessionStorage.getItem('task:'+h.mode))
      const archived=h.archived_tasks?.some(t=>t.id===id) || false
      const t=(archived || h.tasks.some(t=>t.id===id))?await api<Task>('tasks/'+id):undefined
      if(active){setHome(h);setTask(t);setArchiveOpen(archived)}
    }
    init().catch(e=>{if(active)setError(e.message)})
    return ()=>{active=false}
  },[])

  useEffect(()=>{
    if(task?.status!=='in_progress' || busy)return
    let active=true
    const handle=setTimeout(async()=>{
      try{
        const t=await api<Task>(path)
        const h=await loadHome()
        if(active){setHome(h);setTask(t)}
      }catch(e){if(active && e instanceof Error)setError(e.message)}
    },1600)
    return ()=>{active=false;clearTimeout(handle)}
  },[task,busy,path])

  async function act(work:()=>Promise<void>,message='Сохраняем…'){
    if(locked)return
    setBusy(message);setError('');setNote('')
    try{
      await work()
      setHome(await loadHome())
    }catch(e){
      setError(e instanceof Error?e.message:'Не удалось получить ответ сервера.')
      if(task){
        try{
          const latest=await api<Task>(path)
          setTask(latest)
          if(latest.status!==task.status || latest.attempts.length!==task.attempts.length)setModal(undefined)
          setHome(await loadHome())
        }catch{ /* Keep the last known state if the local service is unavailable. */ }
      }
    }finally{setBusy('')}
  }

  function openChat(id: number) {
    drawer.current?.close()
    void act(async()=>show(await api<Task>('tasks/'+id)),'Загружаем…')
  }

  function changeChatArchive(id: number, archived: boolean) {
    void act(async()=>{
      await api('tasks/'+id+'/archive',{archived})
      if(archived && task?.id===id)show()
      if(!archived && archivedChats.length===1)setArchiveOpen(false)
    },archived?'Переносим чат в архив…':'Возвращаем чат…')
  }

  const activeSite = home?.sites.find(
    site => site.id === home.active_project_id
  )

  const [legacy,setLegacy] = useState<{file: File, choices: Record<ZipEncoding,string>}>()

  async function changeSite(target: number | File, encoding?: ZipEncoding) {
    if (locked || task?.status === 'in_progress') return

    setLegacy(undefined)
    setBusy(
      typeof target === 'number'
        ? 'Открываем сайт…'
        : 'Загружаем ZIP-архив…'
    )

    setError('')

    try {
      let projectId: number

      if (typeof target === 'number') {
        projectId = target
      } else {
        const uploaded = await uploadSite(target, encoding)
        projectId = uploaded.id
      }

      const updatedHome = await loadHome(projectId)

      show()
      setHome(updatedHome)
      setArchiveOpen(false)
      setReset(x => x + 1)

    } catch (error) {
      if (target instanceof File && error instanceof ZipEncodingRequired) {
        setLegacy({file:target, choices:error.choices})
        return
      }
      setError(
        error instanceof Error
          ? error.message
          : 'Ошибка открытия сайта'
      )
    } finally {
      setBusy('')
    }
  }

  async function openReview(t:Task){
    const attempt=t.attempts.at(-1)!
    const data=await api<Review>('tasks/'+t.id+'/'+attempt.id+'/review',{})
    setTask(data.task)
    setModal({kind:'review',attempt:data.task.attempts.at(-1)!,token:data.token,checks:data.checks,opinion:data.opinion})
  }
  const review=()=>{
    if(!task || !last)return
    if(task.status==='review')void act(()=>openReview(task),'Проверяем черновик…')
    else if(last.file_diffs.length)setModal({kind:'archive',attempt:last})
    else journal()
  }
  const restoring=task?.status==='rolled_back'
  const undo=()=>act(async()=>{
    const result=await api<Undo>(path+(restoring?'/rollback/undo/preview':'/undo'),{})
    setTask(await api<Task>(path))
    setModal({kind:'rollback',undo:result})
  },restoring?'Готовим возврат правки…':'Готовим откат…')
  function submit(action:string,body:object={},photo?:File){
    void act(async()=>{
      if(photo && task)body={...body,photo:await uploadChatPhoto(task.project_id,photo)}
      if(action==='confirm-preview'){
        const confirmed=await api<Task>(path+'/confirm',body)
        show(confirmed)
        if(confirmed.status!=='confirmed')return
        setBusy(home?.mode==='test'?'Идёт тест без модели…':'Qwen готовит черновик…')
        const result=await api<Task>(path+'/run',{})
        show(result)
        if(result.status==='review')await openReview(result)
        return
      }
      if(action==='continue'){
        const {task:saved}=await api<{task:Task}>(path+'/clarify',body)
        show(saved)
        if(saved.questions.some(q=>!saved.answers[q]?.trim()))show(await api<Task>(path+'/questions',{}))
        return
      }
      if(action==='clarify-scope'){
        const res=await api<{source_task:Task; new_task:Task; duplicate:boolean}>(path+'/clarify-scope',body)
        const next=res.new_task
        setExpanded(undefined)
        show(next)
        if(!res.duplicate && next.request_mode==='free' && !next.forbidden && next.questions.length){
          setBusy('Уточняем задачу…')
          show(await api<Task>('tasks/'+next.id+'/dialogue',{message:''}))
        }
        setNote(res.duplicate?'Открыта уже созданная уточнённая заявка №'+res.new_task.id+'.':'Создана уточнённая заявка №'+res.new_task.id+'.')
        return
      }
      const next=action==='clarify' ? (await api<{task:Task}>(path+'/clarify',body)).task : await api<Task>(path+'/'+action,body)
      if(action==='edit' && next.request_mode==='free')setExpanded(undefined)
      show(next)
      if(action==='return-for-clarification')setNote('Заявка возвращена на уточнение. Введите допустимую формулировку.')
      if(action==='save')setNote('Черновик сохранён в журнале.')
      if(action==='run' && next.status==='review')await openReview(next)
    },action==='dialogue'?'Разбираем ответ…':action==='questions' || action==='continue'?'Qwen уточняет пожелание…':action==='run'?(home?.mode==='test'?'Идёт тест без модели…':'Qwen готовит черновик…'):'Сохраняем…')
  }
  const title=modal?.kind==='rollback'?(restoring?'Отмена отката':'Откат правки')+' · Задача №'+task?.id:
    (modal?.kind==='archive'?'История правок':home?.mode==='test'?'Результат теста без ИИ':'Результат работы агента')+' · Задача №'+task?.id+' · Попытка №'+modal?.attempt.number
    const overviewButton = (
    <button type="button" className={mobile ? 'drawer-overview' : 'header-button'}
      disabled={locked || !activeSite || task?.status === 'in_progress'}
      onClick={()=>{
        drawer.current?.close()
        setError('')
        setOverview(true)
      }}>
      <ChartColumn size={mobile ? 18 : 24}/>Обзор сайта
    </button>
  )

function toggleTheme() {
  const change = () =>
    setTheme(current => current === 'light' ? 'dark' : 'light')

  if (
    !document.startViewTransition ||
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  ) {
    change()
    return
  }

  const transition = document.startViewTransition(() => {
    flushSync(change)
  })

  void transition.ready.catch(() => {})
}

  const nextTheme = theme === 'light' ? 'Тёмная тема' : 'Светлая тема'
  const themeButton = (
    <button type="button" className="header-button theme-toggle"
      aria-label={nextTheme} title={nextTheme}
      onClick={toggleTheme}>
      {theme === 'light' ? <Moon aria-hidden="true"/> : <Sun aria-hidden="true"/>}
      {!mobile && nextTheme}
    </button>
  )

  const siteActions = home && activeSite && (
    <>
      <a
        className={mobile ? 'drawer-overview' : 'header-button'}
        style={{ textDecoration: 'none' }}
        href={task ? previewUrl(home.preview, task.live_preview_url, task) : `${home.preview}/preview/live/${activeSite.slug}/index.html`}
        target="_blank"
        rel="noopener noreferrer"
        onClick={() => drawer.current?.close()}
        title="Открыть текущую рабочую версию сайта в новой вкладке"
      >
        <ExternalLink size={mobile ? 18 : 15}/>Открыть сайт
      </a>
      <button
        type="button"
        className={(mobile ? 'drawer-overview' : 'header-button') + (journalTab !== null ? ' selected' : '')}
        disabled={locked}
        aria-pressed={journalTab !== null}
        onClick={() => {
          drawer.current?.close()
          if (journalTab !== null) setJournalTab(null)
          else journal('tree')
        }}
        title="Открыть журнал проекта и древо версий сайта"
      >
        <GitBranch size={mobile ? 18 : 15}/>Журнал и древо
      </button>
    </>
  )
  const sidebar = (
    <aside className="sidebar">
      {mobile && <div className="tasks-drawer-heading">
        <h2>Задачи</h2>
      </div>}
      <div className="sidebar-logo">
        <div className="sidebar-logo-icon"><Bot size={24}/></div>
        <div><h1>ХИХИ<span>ШНИКИ</span></h1><p>{activeSite?.name || 'Сайт не выбран'}</p></div>
      </div>
      <div className="sidebar-actions">
        <button type="button" className="new-chat-button" disabled={locked || !activeSite} onClick={()=>{
          drawer.current?.close()
          show()
          setReset(x=>x+1)
        }}>
          <Plus size={18}/>Новая задача
        </button>
        {archivedChats.length > 0 && <button type="button" className="chat-archive-toggle"
          aria-expanded={archiveOpen} aria-controls="chat-archive-list" onClick={()=>setArchiveOpen(open=>!open)}>
          <Archive size={16} aria-hidden="true"/><span>Архив</span>
          <small>{archivedChats.length}</small><ChevronDown size={14} aria-hidden="true"/>
        </button>}
      </div>
      {mobile && (
        <nav className="drawer-site-actions" aria-label="Действия с сайтом">
          {overviewButton}
          {siteActions}
        </nav>
      )}
      <div key={activeSite?.id} className="chat-list site-enter">
        {archivedChats.length > 0 && <div id="chat-archive-list" className="chat-archive-list" hidden={!archiveOpen}>
          {archivedChats.map(t=><ChatRow key={t.id} chat={t} current={task?.id===t.id}
            locked={locked} archived open={openChat} changeArchive={changeChatArchive}/>)}
        </div>}
        {home && activeSite && home.tasks.length === 0 && (
          <div className="empty-folder-tasks">
            {archivedChats.length ? 'Нет активных чатов' : 'В этой папке пока нет задач'}
          </div>
        )}
        {home?.tasks.map(t=><ChatRow key={t.id} chat={t} current={task?.id===t.id}
          locked={locked} open={openChat} changeArchive={changeChatArchive}/>)}
      </div>
    </aside>
  )

  return <div className="app-shell">
    {mobile ? (
      <dialog ref={drawer} id="tasks-drawer" className="tasks-drawer" aria-label="Задачи"
        onClick={event=>{
          if (event.target === event.currentTarget) event.currentTarget.close()
        }}>
        {sidebar}
      </dialog>
    ) : sidebar}
    <main>
      <header className="app-header">
        {mobile && <button type="button" className="tasks-menu-button" aria-label="Открыть меню задач"
          aria-haspopup="dialog" aria-controls="tasks-drawer"
          onClick={()=>drawer.current?.showModal()}><Menu size={22}/></button>}
        <div className="header-logo">
          <Bot size={19}/>
          <span>
            {home ? names[home.mode] || home.mode : 'Подключение…'}
          </span>
        </div>

        {mobile && themeButton}
        {(!mobile || task) && <div className="header-right">
          {task && <>
            <button className="header-button" disabled={locked || !last} onClick={review}><Eye/><span className="wide-action">Открыть последнюю правку</span><span className="compact-action">Правка</span></button>
            <button className={'header-button '+(journalTab==='events'?'selected':'')} disabled={locked} onClick={()=>journalTab==='events'?setJournalTab(null):journal('events')}><Clock/>Журнал проекта</button>
            <button className="header-button" disabled={locked || (!restoring && task?.status!=='accepted')} onClick={undo}><Undo2/>{restoring?'Отменить откат':'Откатить'}</button>
          </>}
          {!mobile && themeButton}
        </div>}
      </header>
      <nav className="project-bar" aria-label="Сайты">
        {home && home.sites.length > 0 && (
          <SiteFolders
            mobile={mobile}
            sites={home.sites}
            active={home.active_project_id}
            onSelect={id => void changeSite(id)}
            disabled={locked || task?.status === 'in_progress'}
          />
        )}

        {home?.defense ? <span className="state">Защита · учебный сайт</span> : <label className="upload-site-button" title={mobile ? 'Загрузить ZIP' : undefined}>
          <Plus size={mobile ? 20 : 16} />
          {!mobile && 'Загрузить ZIP'}

          <input
            type="file"
            accept=".zip"
            aria-label="Загрузить ZIP"
            hidden={!mobile}
            disabled={
              !home || locked || task?.status === 'in_progress'
            }
            onChange={e => {
              const file = e.target.files?.[0]

              if (file) {
                void changeSite(file)
              }

              e.target.value = ''
            }}
          />
        </label>}

                {!mobile && activeSite && (
          <SiteActionsMenu>
            {siteActions}
            {overviewButton}
          </SiteActionsMenu>
        )}
      </nav>
      {!modal && !overview && (error || note || busy) && <div role={error?'alert':'status'} className={'status-line '+(error?'notice-warning':'')}>
        {busy?<><LoaderCircle className="spinner" size={16}/>{busy}</>:<>
          {error || note}<button aria-label="Скрыть" onClick={()=>{setError('');setNote('')}}><X size={15}/></button>
        </>}
      </div>}
      {home && (
        !activeSite ? (
          <div className="empty-sites">
            <h2>Добавьте первый сайт</h2>

            <p>
              Загрузите ZIP-архив сайта,
              чтобы начать работу с задачами
            </p>
          </div>
        ) : journalTab ? (
          <Journal
            key={activeSite.slug + '-' + journalTab}
            site={activeSite}
            prefix={home.preview}
            task={task}
            initialTab={journalTab}
            close={()=>setJournalTab(null)}
            openTask={id=>act(async()=>show(await api<Task>('tasks/'+id)),'Загружаем…')}
          />
        ) : task ? (
          <TaskBoard
            key={task.id + '-' + task.journal.at(-1)?.id}
            task={task}
            expanded={expanded===task.id}
            toggleCard={()=>setExpanded(expanded===task.id?undefined:task.id)}
            home={home}
            busy={busy}
            submit={submit}
            review={review}
            undo={undo}
            journal={()=>journal('events')}
            openTask={id=>act(async()=>show(await api<Task>('tasks/'+id)),'Загружаем…')}
          />
        ) : (
          <Landing
            key={reset}
            home={home}
            busy={locked || overview}
            create={(text, mode, photo, acceptanceChecks) =>
              act(async () => {
                const newTask = await api<Task>('tasks', {
                  text,
                  project_id: activeSite.id,
                  request_mode: mode,
                  photo: photo ? await uploadChatPhoto(activeSite.id,photo) : undefined,
                  ...(mode === 'strict' ? { acceptance_checks: acceptanceChecks ?? [] } : {})
                })

                setExpanded(undefined)
                show(newTask)
                if(newTask.request_mode==='free' && !newTask.forbidden && newTask.questions.length){
                  setBusy('Уточняем задачу…')
                  show(await api<Task>('tasks/'+newTask.id+'/dialogue',{message:''}))
                }
              })
            }
          />
        )
      )}
    </main>
    {legacy && <Window title="Как выглядит имя файла?" error="" busy={locked} close={()=>setLegacy(undefined)}>
      <div className="zip-choices">
        <p>В архиве нет отметки UTF-8 у некоторых имён. Выберите верный вариант для всех таких файлов.</p>
        {(['cp866','cp437'] as const).map(code=>
          <button key={code} onClick={()=>void changeSite(legacy.file,code)}>
            <strong>{legacy.choices[code]}</strong>
            <small>{code.toUpperCase()}</small>
          </button>)}
        <p>Оба варианта неверны? Сохраните архив с именами в UTF-8.</p>
        <button onClick={()=>setLegacy(undefined)}>Отменить загрузку</button>
      </div>
    </Window>}
    {home && activeSite && overview && <ProjectPanel site={activeSite} prefix={home.preview} close={close} error={error}
      busy={locked} openTask={id=>act(async()=>show(await api<Task>('tasks/'+id)),'Загружаем…')}/>}
    {home && task && modal && <Window key={title} title={title} error={error} close={close} busy={locked}>
      <Result comparison={modal} task={task} prefix={home.preview} decide={submit} busy={locked} journal={()=>{close();journal('events')}}/>
    </Window>}
  </div>
}
