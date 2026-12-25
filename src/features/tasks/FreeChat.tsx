import {useEffect,useRef,useState} from 'react'
import {Bot,ClipboardList,MousePointer2,SendHorizontal} from 'lucide-react'
import {previewBase,type Task} from '../../shared/api'
import {ChatPhoto,PastedPhoto} from './ChatPhoto'
import {usePastedPhoto} from '../../shared/hooks/usePastedPhoto'

type Props={
  task:Task; prefix:string; test:boolean; busy:string; ready:boolean; open:()=>void; confirm:(preview:boolean)=>void
  scope:React.ReactNode; discard:React.ReactNode; pick:()=>void; answer:(message:string)=>void
  submit:(action:string,body?:object,photo?:File)=>void
}

export default function FreeChat({task:t,prefix,test,busy,ready,open,confirm,submit,scope,discard,pick,answer}:Props){
  const [message,setMessage]=useState('')
  const photo=usePastedPhoto()
  const photosBase=prefix+previewBase(t.live_preview_url)
  const end=useRef<HTMLDivElement>(null)
  const turns=t.dialogue || []
  useEffect(()=>{end.current?.scrollIntoView({block:'nearest'})},[busy,turns.length])
  const last=turns.at(-1)
  const pending=t.status==='draft'
  const batch=!!t.visual_edits?.length
  const chosen=!!(t.visual || t.anchor || batch)
  const preview=t.auto_planned || batch || !chosen
  const missing=t.questions.find(q=>!t.answers[q]?.trim())
  const talk=pending
  const lastRejected=t.attempts.at(-1)?.decision==='rejected' ? t.attempts.at(-1) : undefined
  const isHexColor = /^#[0-9a-f]{6}$/i.test(t.after.trim())
  const send=()=>{
    const text=message.trim()
    if(busy || (!text && !photo.file))return
    const fileToSend = photo.file
    setMessage('')
    photo.remove()
    if(!fileToSend && chosen && !t.auto_planned && !!missing)answer(text)
    else submit('dialogue',{message:text},fileToSend)
  }
  return <section className="free-chat">
    <div className="free-head">
      <div className="free-head-left">
        <strong><Bot size={19}/>Задача №{t.id}</strong>
        <span className="mode-badge is-free">Свободный чат</span>
      </div>
      <div className="free-head-actions">
        {pending && <button type="button" className="header-button" disabled={!!busy} onClick={pick}
          title="Опционально: выбрать элементы визуально или собрать список из нескольких правок">
          <MousePointer2 size={15}/>{chosen ? 'Редактор · изменить' : 'Редактор сайта'}
        </button>}
        <button type="button" className="header-button" disabled={!!busy} onClick={open}>
          <ClipboardList size={15}/>Карточка
        </button>
      </div>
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
      {last?.mode==='fallback' && <small>Модель временно не ответила — использованы правила сервиса.</small>}
      {chosen && !t.auto_planned && t.questions.map(q=>t.answers[q] && !turns.some(turn=>turn.message===t.answers[q]) && ![t.page,t.before,t.expected_result,t.page+'. '+t.change].includes(t.answers[q]) &&
        <p className="assistant-message" key={q}>{t.question_labels[q] || q}<br/>{t.answers[q]}</p>)}
      {pending && chosen && missing && <p className="assistant-message">{t.question_labels[missing] || missing}</p>}
      {pending && chosen && !missing && !ready && !scope && <p className="assistant-message">Уточните детали правки в чате или проверьте поля в карточке.</p>}
      {pending && (ready || scope) && <>
        {last?.response!==t.change+' Ссылки останутся прежними. Подтверждаете?' && !turns.length &&
          <p className="assistant-message">{t.change}</p>}
        <div className="free-summary">
          <div className="free-summary-head">
            <strong>{t.title || 'Готовый черновик правки'}</strong>
            <span className="free-summary-page">{t.page}</span>
          </div>
          <p className="free-summary-change">
            <span>{t.before} → </span>
            {isHexColor && <span className="color-dot" style={{backgroundColor:t.after.trim()}} aria-hidden="true"/>}
            <strong>{t.after}</strong>
          </p>
          {t.acceptance_checks.length > 0 && <ul className="free-summary-checks">
            {t.acceptance_checks.map((line,i)=><li key={i}>{line}</li>)}
          </ul>}
          {scope}
          <div className="free-summary-actions">
            {discard}
            <button type="button" className="task-submit" disabled={!!busy || !ready} onClick={()=>confirm(!!preview)}>
              {preview?'Подтвердить и показать результат':'Подтвердить карточку'}
            </button>
          </div>
          <p className="free-summary-hint">
            {preview
              ? 'Подготовлю черновик для сравнения — сайт изменится только после вашей приёмки. Можно также написать в чат, чтобы скорректировать детали.'
              : 'Можно подтвердить сразу или написать в чат, чтобы скорректировать детали.'}
          </p>
        </div>
      </>}
      {!ready && pending && !chosen && !turns.length && !busy && <p className="assistant-message">
        {talk?t.questions.find(q=>!t.answers[q]) || 'Опишите желаемый результат своими словами или задайте вопрос по сайту.':'Откройте карточку, чтобы уточнить место правки.'}</p>}
      {t.status==='confirmed' && <div className="assistant-message">
        <p>Карточка подтверждена. Подготовить черновик для просмотра?</p>
        <button type="button" className="task-submit" disabled={!!busy} onClick={()=>submit('run')}>{test?'Выполнить тест':'Передать агенту'}</button>
        <button type="button" className="quiet" disabled={!!busy} onClick={()=>submit('edit')}>Изменить карточку</button>
      </div>}
      {!(pending && (ready || scope)) && discard}
      {busy && <small>{busy}</small>}
      <div ref={end}/>
    </div>
    {talk && <div className="chat-input photo-composer">
      <PastedPhoto draft={photo} disabled={!!busy}/>
      <div className="photo-composer-row">
        <textarea className="chat-textarea" rows={2}
          placeholder={ready
            ? 'Напишите, что скорректировать (например: «сделай темнее»), или нажмите «Подтвердить»…'
            : 'Напишите ассистенту своими словами или задайте вопрос по сайту…'}
          aria-label="Ответ агенту"
          value={message} maxLength={4000} disabled={!!busy} onChange={e=>setMessage(e.target.value)} onPaste={batch ? undefined : photo.paste}
          onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.repeat&&!e.nativeEvent.isComposing){e.preventDefault();send()}}}/>
        <button type="button" className="send-button" aria-label="Отправить ответ" disabled={!!busy||(!message.trim()&&!photo.file)} onClick={send}><SendHorizontal size={17}/></button>
      </div>
    </div>}
  </section>
}
