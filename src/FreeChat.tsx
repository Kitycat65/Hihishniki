import {useEffect,useRef,useState} from 'react'
import {Bot,ClipboardList,SendHorizontal} from 'lucide-react'
import type {Task} from './api'

type Props={
  task:Task; test:boolean; busy:string; ready:boolean; open:()=>void; confirm:()=>void
  submit:(action:string,body?:object)=>void
}

export default function FreeChat({task:t,test,busy,ready,open,confirm,submit}:Props){
  const [message,setMessage]=useState('')
  const end=useRef<HTMLDivElement>(null)
  useEffect(()=>{end.current?.scrollIntoView({block:'nearest'})},[busy])
  const turns=t.dialogue || []
  const last=turns.at(-1)
  const pending=t.status==='draft'
  const talk=pending && !t.anchor && !t.visual && (t.questions.length>0 ||
    (t.training && ['label','color'].includes(t.operation)))
  const send=()=>{
    if(!busy && message.trim())submit('dialogue',{message:message.trim()})
  }
  return <section className="free-chat">
    <div className="free-head">
      <strong><Bot size={19}/>Задача №{t.id}</strong>
      <button className="header-button" disabled={!!busy} onClick={open}><ClipboardList/>Открыть карточку</button>
    </div>
    <div className="free-thread" role="log">
      <p className="user-message">{t.source_message}</p>
      {turns.map((turn,i)=><div key={i}>
        {turn.message && <p className="user-message">{turn.message}</p>}
        <p className="assistant-message">{turn.response}</p>
      </div>)}
      {last?.mode==='fallback' && <small>Qwen не ответила. Использованы правила сервиса.</small>}
      {ready && <>
        {last?.response!==t.change+' Ссылки останутся прежними. Подтверждаете?' &&
          <p className="assistant-message">{t.change}</p>}
        <div className="free-summary">
          <strong>{t.page}</strong>
          <p>{t.before} → {t.after}</p>
          {t.acceptance_checks.map((line,i)=><p key={i}>{line}</p>)}
          <button className="task-submit" disabled={!!busy} onClick={confirm}>Подтвердить карточку</button>
        </div>
      </>}
      {!ready && pending && !turns.length && !busy && <p className="assistant-message">
        {talk?t.questions.find(q=>!t.answers[q]) || 'Опишите желаемый результат.':'Откройте карточку, чтобы уточнить место правки.'}</p>}
      {t.status==='confirmed' && <div className="assistant-message">
        <p>Карточка подтверждена. Подготовить черновик для просмотра?</p>
        <button className="task-submit" disabled={!!busy} onClick={()=>submit('run')}>{test?'Выполнить тест':'Передать агенту'}</button>
        <button className="quiet" disabled={!!busy} onClick={()=>submit('edit')}>Изменить карточку</button>
      </div>}
      {busy && <small>{busy}</small>}
      <div ref={end}/>
    </div>
    {talk && <div className="chat-input">
      <textarea className="chat-textarea" rows={2} placeholder={ready?'Уточните правку или подтвердите карточку':'Ответьте своими словами…'} aria-label="Ответ агенту"
        value={message} maxLength={4000} disabled={!!busy} onChange={e=>setMessage(e.target.value)}
        onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();send()}}}/>
      <button className="send-button" aria-label="Отправить ответ" disabled={!!busy||!message.trim()} onClick={send}><SendHorizontal size={17}/></button>
    </div>}
  </section>
}
