import { useState, useEffect } from 'react'
import { motion } from 'framer-motion'
import { Plus, SendHorizontal, MessageSquare, Bot, Eye, Clock, Undo2, LoaderCircle, X, Mic, MicOff } from 'lucide-react'
import logo from './assets/logo_01.png'
import { api, names, type Home, type Task, type Review, type Undo } from './api'
import Journal from './Journal'
import TaskBoard from './TaskBoard'
import Result, { Window, type Comparison } from './Result'
import './App.css'
import './Integration.css'

function Landing({home,busy,create}:{home:Home; busy:boolean; create:(text:string)=>void}) {
  const [input,setInput]=useState('')
  const [chosen,setChosen]=useState('')
  const [listening,setListening]=useState(false)
  const SpeechApi = typeof window !== 'undefined'
    ? ((window as unknown as Record<string, unknown>).SpeechRecognition || (window as unknown as Record<string, unknown>).webkitSpeechRecognition)
    : undefined

  function toggleVoice() {
    if (!SpeechApi || listening) return
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const rec = new (SpeechApi as any)()
    rec.lang = 'ru-RU'
    rec.interimResults = false
    rec.onstart = () => setListening(true)
    rec.onend = () => setListening(false)
    rec.onerror = () => setListening(false)
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    rec.onresult = (e: any) => {
      const text = e.results?.[0]?.[0]?.transcript || ''
      if (text) { setInput(prev => (prev ? prev + ' ' + text : text)); setChosen('') }
    }
    rec.start()
  }

  return <div className="workspace">
    <section className="chat-panel welcome">
      <motion.div initial={{opacity:0,scale:.97}} animate={{opacity:1,scale:1}} className="welcome-logo">
        <img src={logo} alt="Хихишники"/>
      </motion.div>
      <div className="compose">
        <h2>Что нужно изменить на сайте?</h2>
        <div className="chat-input">
          <textarea className="chat-textarea" placeholder="Напишите пожелание заказчика или надиктуйте голосом" aria-label="Исходное сообщение"
            rows={3} maxLength={4000} value={input} disabled={busy}
            onChange={e=>{setInput(e.target.value);setChosen('')}}
            onKeyDown={e=>{
              if(e.key==='Enter' && !e.shiftKey && !e.nativeEvent.isComposing){
                e.preventDefault()
                if(input.trim() && !busy)create(input)
              }
            }}/>
          <div className="chat-toolbar">
            <span>Примеры</span>
            <div className="examples">{home.messages.map(m=><button key={m.id}
              className={'tool-button '+(chosen===m.id?'selected':'')} disabled={busy} title={m.text}
              onClick={()=>{setInput(m.text);setChosen(m.id)}}>{m.id}</button>)}</div>
            {Boolean(SpeechApi) && <button type="button" className={'tool-button '+(listening?'selected':'')}
              aria-label="Голосовой ввод" title={listening?'Слушаю…':'Надиктовать задачу голосом'}
              disabled={busy} onClick={toggleVoice}>{listening?<MicOff size={16}/>:<Mic size={16}/>}</button>}
            <button className="send-button" aria-label="Создать карточку" title="Создать карточку"
              disabled={busy || !input.trim()} onClick={()=>create(input)}><SendHorizontal size={18}/></button>
          </div>
        </div>
        <small>Сначала вы проверите карточку. Агент получит задание только после подтверждения.</small>
      </div>
    </section>
  </div>
}

export default function App() {
  const [home,setHome]=useState<Home>()
  const [task,setTask]=useState<Task>()
  const [busy,setBusy]=useState('')
  const [error,setError]=useState('')
  const [modal,setModal]=useState<Comparison|'journal'>()
  const [reset,setReset]=useState(0)
  const [note,setNote]=useState('')
  const locked=!!busy
  const path='tasks/'+task?.id
  const last=task?.attempts.at(-1)
  const journal=()=>{setError('');setModal('journal')}
  const close=()=>{setError('');setModal(undefined)}
  const show=(next?:Task)=>{
    setTask(next)
    if(next)sessionStorage.setItem('task:'+home?.mode,String(next.id))
    else sessionStorage.removeItem('task:'+home?.mode)
    setNote('')
    close()
  }

  useEffect(()=>{
    let active=true
    async function init(){
      const h=await api<Home>('home')
      const id=Number(sessionStorage.getItem('task:'+h.mode))
      const t=h.tasks.some(t=>t.id===id)?await api<Task>('tasks/'+id):undefined
      if(active){setHome(h);setTask(t)}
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
        const h=await api<Home>('home')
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
      setHome(await api<Home>('home'))
    }catch(e){
      setError(e instanceof Error?e.message:'Не удалось получить ответ сервера.')
      if(task){
        try{
          const latest=await api<Task>(path)
          setTask(latest)
          if(latest.status!==task.status || latest.attempts.length!==task.attempts.length)setModal(undefined)
          setHome(await api<Home>('home'))
        }catch{ /* Keep the last known state if the local service is unavailable. */ }
      }
    }finally{setBusy('')}
  }
  async function openReview(t:Task){
    const attempt=t.attempts.at(-1)!
    const data=await api<Review>('tasks/'+t.id+'/'+attempt.id+'/review',{})
    setTask(data.task)
    setModal({kind:'review',attempt:data.task.attempts.at(-1)!,token:data.token})
  }
  const review=()=>{
    if(!task || !last)return
    if(task.status==='review')void act(()=>openReview(task),'Проверяем черновик…')
    else if(last.file_diffs.length)setModal({kind:'archive',attempt:last})
    else journal()
  }
  const undo=()=>act(async()=>{
    const result=await api<Undo>(path+'/undo',{})
    setTask(await api<Task>(path))
    setModal({kind:'rollback',undo:result})
  },'Готовим откат…')
  function submit(action:string,body:object={}){
    void act(async()=>{
      const next=await api<Task>(path+'/'+action,body)
      show(next)
      if(action==='save')setNote('Черновик сохранён в журнале.')
      if(action==='run' && next.status==='review')await openReview(next)
    },action==='run'?(home?.mode==='test'?'Идёт тест без модели…':'Qwen готовит черновик…'):'Сохраняем…')
  }
  const title=modal==='journal'?'Журнал задачи №'+task?.id:
    modal?.kind==='rollback'?'Откат правки · Задача №'+task?.id:
    (modal?.kind==='archive'?'История правок':'Результат работы агента')+' · Задача №'+task?.id+' · Попытка №'+modal?.attempt.number
  return <div className="app-shell">
    <aside className="sidebar">
      <div className="sidebar-logo">
        <div className="sidebar-logo-icon"><Bot size={24}/></div>
        <div><h1>ХИХИ<span>ШНИКИ</span></h1><p>Открытый город</p></div>
      </div>
      <button className="new-chat-button" disabled={locked || !home} onClick={()=>{show();setReset(x=>x+1)}}>
        <Plus size={18}/>Новая задача
      </button>
      <div className="chat-list">
        {home?.tasks.map(t=><button key={t.id} title={t.title} disabled={locked}
          className={'chat-item '+(task?.id===t.id?'active':'')} aria-current={task?.id===t.id?'page':undefined}
          onClick={()=>act(async()=>show(await api<Task>('tasks/'+t.id)),'Загружаем…')}>
          <MessageSquare size={15}/>
          <span className="chat-title">{t.title}<small>№{t.id} · {names[t.status]}</small></span>
        </button>)}
      </div>
    </aside>
    <main>
      <header className="app-header">
        <div className="header-logo"><Bot size={19}/><span>{home?names[home.mode] || home.mode:'Подключение…'}</span></div>
        <div className="header-right">
          <button className="header-button" disabled={locked || !last} onClick={review}><Eye/>Открыть последнюю правку</button>
          <button className="header-button" disabled={locked || !task} onClick={journal}><Clock/>Журнал</button>
          <button className="header-button" disabled={locked || task?.status!=='accepted'} onClick={undo}><Undo2/>Откатить</button>
        </div>
      </header>
      {!modal && (error || note || busy) && <div role={error?'alert':'status'} className={'status-line '+(error?'notice-warning':'')}>
        {busy?<><LoaderCircle className="spinner" size={16}/>{busy}</>:<>
          {error || note}<button aria-label="Скрыть" onClick={()=>{setError('');setNote('')}}><X size={15}/></button>
        </>}
      </div>}
      {home && (task ? <TaskBoard key={task.id+'-'+task.journal.at(-1)?.id} task={task} home={home}
        busy={busy} submit={submit} review={review} undo={undo} journal={journal}/> :
        <Landing key={reset} home={home} busy={locked} create={text=>act(async()=>show(await api<Task>('tasks',{text})))}/>)}
    </main>
    {home && task && modal && <Window key={title} title={title} error={error} close={close} busy={locked}>
      {modal==='journal'?<Journal task={task} compare={attempt=>setModal({kind:'archive',attempt})}/>:
        <Result comparison={modal} task={task} prefix={home.preview} decide={submit} busy={locked} journal={journal}/>}
    </Window>}
  </div>
}

