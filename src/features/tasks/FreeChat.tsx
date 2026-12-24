import {useEffect,useRef,useState} from 'react'
import {Bot,ClipboardList,SendHorizontal} from 'lucide-react'
import {toolNames} from '../../shared/toolHints'
import {previewBase,type Task} from '../../shared/api'
import {ChatPhoto,PastedPhoto} from './ChatPhoto'
import {usePastedPhoto} from '../../shared/hooks/usePastedPhoto'

type Props={
  task:Task; prefix:string; test:boolean; busy:string; ready:boolean; open:()=>void; confirm:(preview:boolean)=>void
  scope:React.ReactNode; pick:()=>void; answer:(message:string)=>void
  submit:(action:string,body?:object,photo?:File)=>void
}

export default function FreeChat({task:t,prefix,test,busy,ready,open,confirm,submit,scope,pick,answer}:Props){
  const [message,setMessage]=useState('')
  const photo=usePastedPhoto()
  const photosBase=prefix+previewBase(t.live_preview_url)
  const end=useRef<HTMLDivElement>(null)
  useEffect(()=>{end.current?.scrollIntoView({block:'nearest'})},[busy])
  const turns=t.dialogue || []
  const last=turns.at(-1)
  const pending=t.status==='draft'
  const tool=last?.tool
  const batch=!!t.visual_edits?.length
  const chosen=!!(t.visual || t.anchor || batch)
  const preview=t.auto_planned || batch || !chosen
  const missing=t.questions.find(q=>!t.answers[q]?.trim())
  const talk=pending
  const lastRejected=t.attempts.at(-1)?.decision==='rejected' ? t.attempts.at(-1) : undefined
  const send=()=>{
    const text=message.trim()
    if(busy || (!text && !photo.file))return
    if(!photo.file && chosen && !t.auto_planned && !!missing)answer(text)
    else submit('dialogue',{message:text},photo.file)
  }
  return <section className="free-chat">
    <div className="free-head">
      <strong><Bot size={19}/>Задача №{t.id}</strong>
      <button className="header-button" disabled={!!busy} onClick={open}><ClipboardList/>Открыть карточку</button>
    </div>
    <div className="free-thread" role="log">
      <div className="user-message">{t.source_message}<ChatPhoto base={photosBase} path={t.request_photo}/></div>
      {turns.map((turn,i)=><div key={i}>
        {(turn.message || turn.photo) && <div className="user-message">{turn.message}<ChatPhoto base={photosBase} path={turn.photo}/></div>}
        <p className="assistant-message">{turn.response}</p>
      </div>)}
      {pending && lastRejected?.comment && <p className="assistant-message">
        Замечание по попытке №{lastRejected.number}: {lastRejected.comment}
      </p>}
      {last?.mode==='fallback' && <small>Qwen не ответила. Использованы правила сервиса.</small>}
      {pending && <button className="header-button" disabled={!!busy} onClick={pick}>
        {chosen?'Изменить выбор':tool && tool!=='ask'?'Открыть редактор · '+toolNames[tool]:'Выбрать на сайте'}
      </button>}
      {chosen && !t.auto_planned && t.questions.map(q=>t.answers[q] && !turns.some(turn=>turn.message===t.answers[q]) && ![t.page,t.before,t.expected_result,t.page+'. '+t.change].includes(t.answers[q]) &&
        <p className="assistant-message" key={q}>{t.question_labels[q] || q}<br/>{t.answers[q]}</p>)}
      {pending && chosen && missing && <p className="assistant-message">{t.question_labels[missing] || missing}</p>}
      {pending && chosen && !missing && !ready && !scope && <p className="assistant-message">Проверьте недостающие поля в карточке или измените выбор на сайте.</p>}
      {pending && (ready || scope) && <>
        {last?.response!==t.change+' Ссылки останутся прежними. Подтверждаете?' &&
          <p className="assistant-message">{t.change}</p>}
        <div className="free-summary">
          <strong>{t.page}</strong>
          <p>{t.before} → {t.after}</p>
          {t.acceptance_checks.map((line,i)=><p key={i}>{line}</p>)}
          {scope}
          <button className="task-submit" disabled={!!busy || !ready} onClick={()=>confirm(!!preview)}>
            {preview?'Подтвердить и показать результат':'Подтвердить карточку'}
          </button>
          {preview && <p>Подготовлю черновик. Сайт изменится только после вашей приёмки.</p>}
        </div>
      </>}
      {!ready && pending && !chosen && !turns.length && !busy && <p className="assistant-message">
        {talk?t.questions.find(q=>!t.answers[q]) || 'Опишите желаемый результат.':'Откройте карточку, чтобы уточнить место правки.'}</p>}
      {t.status==='confirmed' && <div className="assistant-message">
        <p>Карточка подтверждена. Подготовить черновик для просмотра?</p>
        <button className="task-submit" disabled={!!busy} onClick={()=>submit('run')}>{test?'Выполнить тест':'Передать агенту'}</button>
        <button className="quiet" disabled={!!busy} onClick={()=>submit('edit')}>Изменить карточку</button>
      </div>}
      {busy && <small>{busy}</small>}
      <div ref={end}/>
    </div>
    {talk && <div className="chat-input photo-composer">
      <PastedPhoto draft={photo} disabled={!!busy}/>
      <div className="photo-composer-row">
        <textarea className="chat-textarea" rows={2} placeholder={ready?'Уточните правку или подтвердите карточку':'Ответьте своими словами…'} aria-label="Ответ агенту"
          value={message} maxLength={4000} disabled={!!busy} onChange={e=>setMessage(e.target.value)} onPaste={batch ? undefined : photo.paste}
          onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.repeat&&!e.nativeEvent.isComposing){e.preventDefault();send()}}}/>
        <button className="send-button" aria-label="Отправить ответ" disabled={!!busy||(!message.trim()&&!photo.file)} onClick={send}><SendHorizontal size={17}/></button>
      </div>
    </div>}
  </section>
}
