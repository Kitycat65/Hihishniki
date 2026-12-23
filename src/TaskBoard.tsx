import { useState } from 'react'
import VisualPicker from './VisualPicker'
import { MousePointer2, ChevronRight, Bot, Clock, Eye, SendHorizontal, Undo2, Pencil, Save } from 'lucide-react'
import { names, previewUrl, time, type Edit, type Home, type Task } from './api'
import { CardSummary } from './Journal'

type Props={
  task:Task; home:Home; busy:string; submit:(action:string,body?:object)=>void
  review:()=>void; undo:()=>void; journal:()=>void
}

function fields(t:Task):Edit {
  const {title,page,change,expected_result,acceptance_checks,answers,before,after,operation,visual,anchor,scope_change}=t
  return {title,page,change,expected_result,acceptance_checks,answers,before,after,operation,visual,anchor,scope_change}
}

export default function TaskBoard({task:t,home,busy,submit,review,undo,journal}:Props){
  const [form,setForm]=useState(()=>fields(t))
  const [picking,setPicking]=useState(false)
  const [manual,setManual]=useState<Edit | null>(null)
  const [reason,setReason]=useState('')
  const [declining,setDeclining]=useState(false)
  const pending=t.status==='draft'
  const editable=pending && !t.forbidden
  const canRun=['confirmed','rejected'].includes(t.status)
  const last=t.attempts.at(-1)
  const checks=form.acceptance_checks.map(s=>s.trim()).filter(Boolean)
  const card={...form,acceptance_checks:checks}
  const missing=t.questions.filter(q=>!form.answers[q]?.trim())
  const visual=form.operation==='visual'
  const structured=!t.questions.length
  const marked=!structured && !!form.anchor && !form.scope_change
  const fixed=!['label','color','visual'].includes(form.operation), color=form.operation==='color'
  function suggestion(q:string) {
    if(marked && /на какой (?:именно )?странице/i.test(q))return form.page
    if(marked && /какую кнопку/i.test(q) && form.anchor?.label.startsWith('Кнопка'))return form.anchor.label
    if(!visual)return ''
    if(/на какой (?:именно )?странице/i.test(q))return form.page
    if(/какую кнопку/i.test(q) && form.before.startsWith('Кнопка'))return form.before
    if(/какой конкретно элемент/i.test(q))return form.before
    if(/как проверить|какой точный результат/i.test(q))return form.expected_result
    if(/где и что/i.test(q))return form.page+'. '+form.change
    return ''
  }
  const canConfirm=editable && (t.training || visual) && !marked && !missing.length && checks.length>0 &&
    [form.title,form.page,form.change,form.expected_result,form.before,form.after].every(s=>s.trim()) &&
    (!color || /^#[0-9a-f]{6}$/i.test(form.after))
  const dirty=JSON.stringify(form)!==JSON.stringify(fields(t))
  const locked=Boolean(busy)
  const statusText:Record<string,string>={
    draft: t.forbidden?'Запрос запрещён. Удаление, публикация и команды недоступны.':
      missing.length?'Уточните детали у заказчика и внесите ответы ниже.':
      !t.training && !visual?'Укажите место правки через «Выбрать на сайте».':'Проверьте объём правки и подтвердите карточку.',
    confirmed:'Карточка подтверждена. Можно передать её агенту.',
    rejected:'Попытка возвращена. При повторном запуске агент получит ваш комментарий.',
    in_progress:'Агент готовит предложение. Рабочий сайт не меняется.',
    review:'Черновик готов. Сравните его с рабочей версией и примите решение.',
    accepted:'Правка принята. Ниже показана текущая рабочая версия сайта.',
    rolled_back:'Правка отменена. Ниже показана текущая рабочая версия сайта.',
    declined:t.decline_reason
  }
  function field(key:'title'|'page'|'change'|'expected_result'|'before'|'after',label:string,hint='',lines=0) {
    const props={value:form[key], placeholder:hint, required:true, 'aria-label':label,disabled:locked,
      onChange:(e:React.ChangeEvent<HTMLInputElement|HTMLTextAreaElement>)=>setForm({...form,[key]:e.target.value})}
    return <div className="task-field">
      <label htmlFor={key}>{label}<span>*</span></label>
      {lines?<textarea id={key} rows={lines} {...props}/>:<input id={key} {...props} readOnly={(fixed || visual || !!form.anchor) && ['before','after','page'].includes(key)}/>}
    </div>
  }
  return <div className="workspace workspace-active">
    <section className="chat-panel">
      <div className="discussion">
        <div className="user-message">
          <div className="message-author">Заказчик · {t.source_message_id || 'Заявка №'+t.id} · {time(t.created_at)}</div>
          <p>{t.source_message}</p>
        </div>
        <div className="assistant-message">
          <div className="message-author"><Bot size={16}/>ХИХИШНИКИ · Задача №{t.id}</div>
          <p>{statusText[t.status]}</p>
          {t.request_mode==='free' && editable && !visual && !form.anchor && <small>
            Уточнения без ИИ · {t.helper_reply || 'Проверьте заполненные поля.'}
          </small>}
          {t.questions.length>0 && editable && <div className="questions">{t.questions.map(q=>
            <div key={q}><label>{q}<input value={form.answers[q]||''} placeholder="Ответ модератора"
              disabled={locked} onChange={e=>setForm({...form,answers:{...form.answers,[q]:e.target.value}})}/></label>
              {suggestion(q) && !form.answers[q]?.trim() && <button className="pick-answer" disabled={locked}
                onClick={()=>setForm({...form,answers:{...form.answers,[q]:suggestion(q)}})}>
                Вставить из карточки · {suggestion(q)}</button>}
            </div>
          )}</div>}
          {editable && t.request_mode==='free' && !form.anchor && !visual && t.questions.length>0 &&
            <button className="header-button" disabled={locked || !dirty || !Object.values(form.answers).some(a=>a.trim()) ||
              JSON.stringify({...form,answers:t.answers})!==JSON.stringify(fields(t))}
              onClick={()=>submit('clarify',{answers:form.answers})}>Учесть ответы в карточке</button>}
        </div>
        {last && <div className="assistant-message">
          <div className="message-author">Попытка №{last.number} · {names[last.mode]} · {time(last.created_at)}</div>
          <p>{names[last.decision]} · {last.summary}</p>
          {last.comment && <blockquote>{last.comment}</blockquote>}
          <div className="buttons">
            {t.status==='review' && <button className="result-accept" disabled={locked} onClick={review}><Eye/>Сравнить версии</button>}
            <button className="header-button" disabled={locked} onClick={journal}><Clock/>Все попытки</button>
          </div>
        </div>}
        {['accepted','rolled_back'].includes(t.status) &&
          <iframe title="Рабочая версия" sandbox="allow-scripts" src={previewUrl(home.preview,t.live_preview_url,t)}/>}
      </div>
    </section>
    <section className="task-panel">
      <div className="task-header row-between">Карточка задачи и уточнения
        <span className={'state '+t.status}>{names[t.status]}</span>
      </div>
      <div className="task-form">
        {editable ? <>
          <button className="pick-launch" disabled={locked} onClick={()=>setPicking(true)}>
            <MousePointer2 size={20}/><span>{visual || form.anchor?'Изменить выбор':'Выбрать на сайте'}
              <small>{visual?form.before:form.anchor?.label || (!t.training?'Выбрать страницу и примерить правку':structured?'Открыть все инструменты редактора':'Примерить правку или отметить элемент')}</small>
            </span><ChevronRight size={17}/></button>
          {picking && <VisualPicker task={t} prefix={home.preview} form={form} close={()=>setPicking(false)}
            apply={next=>{if(!manual)setManual(form);setForm(next);setPicking(false)}}/>}
          {manual && <button className="quiet" disabled={locked} onClick={()=>{
            setForm({...manual,answers:form.answers});setManual(null)
          }}>Отменить выбор</button>}
          {!manual && form.anchor && !form.scope_change && <button className="quiet" disabled={locked}
            onClick={()=>setForm({...form,anchor:null})}>Снять выделение</button>}
          {t.training && !manual && !structured && (visual || form.scope_change) && <button className="quiet" disabled={locked}
            onClick={()=>setForm({...fields(t),answers:form.answers,operation:'label',anchor:null,scope_change:false,
              visual:null,before:'',after:'',change:'',title:'',expected_result:'',acceptance_checks:[],page:''})}>
            Вернуться к ручному заполнению</button>}
          {form.scope_change && <div className="task-notice notice-warning">Сверьте выбранную правку с заказчиком. После подтверждения агент выполнит только её.</div>}
          <div className="task-notice">
            {marked?'Место отмечено для уточнения. Нажмите «Изменить выбор» и задайте правку в редакторе.':
              missing.length?'Осталось ответить на вопросы · '+missing.length:
              visual?'Проверьте выбранную правку и ответы перед подтверждением.':
              !t.training?'Выберите элемент и задайте правку в редакторе сайта.':
              (structured || form.anchor) && !fixed?'Новая подпись появится на всех карточках каталога.':
              fixed?'Проверьте место и результат выбранной правки.':
              'Доступны подпись или фон кнопок на всех карточках каталога · index.html'}
          </div>
          <div className="task-row">
            {field('title','Название задачи','Как назвать задачу?')}
            {field('page','Целевая страница',t.training?'Каталог':'Выберите на сайте')}
          </div>
          {field('change','Что изменить','Опишите одну правку',2)}
          {t.training && !marked && !form.anchor && !structured && !fixed && !visual && <div className="task-field">
            <label htmlFor="operation">Вид правки</label>
            <select id="operation" value={form.operation} disabled={locked}
              onChange={e=>setForm({...form,operation:e.target.value as Edit['operation'],after:''})}>
              <option value="label">Подпись кнопки</option><option value="color">Цвет фона кнопки</option>
            </select>
          </div>}
          {t.training && !marked && !visual && <div className="task-row">
            {field('before',fixed?'Было':'Текущая подпись')}
            {field('after',fixed?'Стало':color?'Цвет фона':'Новая подпись',color?'#FF9D24':'')}
          </div>}
          {field('expected_result','Ожидаемый результат','Что увидит посетитель?',2)}
          <div className="task-field">
            <label htmlFor="checks">Критерии приёмки · по одному в строке<span>*</span></label>
            <textarea rows={3} id="checks" disabled={locked} placeholder="Как проверить результат?"
              value={form.acceptance_checks.join('\n')}
              onChange={e=>setForm({...form,acceptance_checks:e.target.value.split('\n')})}/>
          </div>
          <div className="task-footer">
            <button className="header-button" disabled={locked || !dirty} onClick={()=>submit('save',card)}><Save/>Сохранить черновик</button>
            <button className="task-submit" disabled={locked || !canConfirm} onClick={()=>submit('confirm',card)}>Подтвердить карточку</button>
          </div>
          {dirty && <small>В журнал попадут сохранённые изменения.</small>}
        </> : <>
          <CardSummary card={t}/>
          {canRun && <div className="task-footer">
            <button className="header-button" disabled={locked} onClick={()=>submit('edit')}><Pencil/>Изменить карточку</button>
            <button className="task-submit" disabled={locked} onClick={()=>submit('run')}>
              <SendHorizontal/>{home.mode==='test'?'Выполнить тест':last?'Повторить попытку':'Передать агенту'}
            </button>
          </div>}
          {t.status==='review' && last && <>
            <button className="task-submit" disabled={locked} onClick={review}>Открыть правку №{last.number}</button>
            <details className="return-draft">
              <summary>Вернуть на доработку без приёмки</summary>
              <div className="task-field">
                <label htmlFor="reason">Если черновик устарел, укажите, что перепроверить</label>
                <input id="reason" maxLength={1500} value={reason} onChange={e=>setReason(e.target.value)}/>
                <button className="header-button" disabled={locked || reason.trim().length<3}
                  onClick={()=>submit(last.id+'/reject',{comment:reason})}>Вернуть попытку №{last.number}</button>
              </div>
            </details>
          </>}
          {t.status==='accepted' && <button className="header-button" disabled={locked} onClick={undo}><Undo2/>Посмотреть откат</button>}
        </>}
        {pending && (declining || t.forbidden ? <div className="task-field">
          <label htmlFor="decline">Причина отказа без запуска агента</label>
          <input id="decline" value={reason} onChange={e=>setReason(e.target.value)}/>
          <div className="buttons">
            <button className="header-button" disabled={locked || reason.trim().length<3}
              onClick={()=>submit('decline',{reason})}>Подтвердить отказ</button>
            {!t.forbidden && <button className="header-button" onClick={()=>setDeclining(false)}>Отмена</button>}
          </div>
        </div>:<button className="quiet" disabled={locked} onClick={()=>setDeclining(true)}>Отклонить заявку без запуска</button>)}
      </div>
    </section>
  </div>
}
