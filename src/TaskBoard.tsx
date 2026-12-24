import { useState } from 'react'
import FreeChat from './FreeChat'
import VisualPicker from './VisualPicker'
import ClarifyScope from './ClarifyScope'
import ScopeExtension from './scope-extension/ScopeExtension'
import type { ScopeExtensionState } from './scope-extension/types'
import { MousePointer2, ChevronRight, Bot, Clock, Eye, SendHorizontal, Undo2, Pencil, Save } from 'lucide-react'
import { names, previewUrl, time, type Edit, type Home, type Task } from './api'
import { CardSummary } from './Journal'

type Props={
  expanded:boolean; toggleCard:()=>void
  task:Task; home:Home; busy:string; submit:(action:string,body?:object)=>void
  review:()=>void; undo:()=>void; journal:()=>void; openTask?:(id:number)=>void
}

function fields(t:Task):Edit {
  const {title,page,change,expected_result,acceptance_checks,answers,before,after,operation,visual,anchor,scope_change}=t
  return {title,page,change,expected_result,acceptance_checks,answers,before,after,operation,visual,anchor,scope_change}
}

export default function TaskBoard({task:t,expanded,toggleCard,home,busy,submit,review,undo,journal,openTask}:Props){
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
  const [edits,setEdits]=useState<Record<string,string>>({})
  const [extra,setExtra]=useState<string[]>([])
  const editingQuestions=!!Object.keys(edits).length || !!extra.length
  const card={...form,acceptance_checks:checks,question_edits:edits,extra_questions:extra}
  const missing=t.questions.filter(q=>!form.answers[q]?.trim())
  const aiQuestions=t.has_suggestions
  const [allQuestions,setAllQuestions]=useState(false)
  const dialogue=aiQuestions && t.request_mode==='free' && !form.anchor && !form.visual && home.mode!=='test'
  const nextQuestion=t.questions.find(q=>!t.answers[q]?.trim())
  const visibleQuestions=dialogue && !allQuestions && nextQuestion
    ? t.questions.filter(q=>q===nextQuestion || t.answers[q]?.trim()) : t.questions
  const visual=form.operation==='visual'
  const structured=t.structured ?? !t.questions.length
  const marked=!structured && !!form.anchor && !form.scope_change
  const fixed=!['label','color','visual'].includes(form.operation), color=form.operation==='color'
  function suggestion(q:string,selection=form) {
    if(marked && /на какой (?:именно )?странице/i.test(q))return selection.page
    if(marked && /какую кнопку/i.test(q) && selection.anchor?.label.startsWith('Кнопка'))return selection.anchor.label
    if(!selection.visual)return ''
    if(/на какой (?:именно )?странице/i.test(q))return selection.page
    if(/какую кнопку/i.test(q) && selection.before.startsWith('Кнопка'))return selection.before
    if(/какой конкретно элемент/i.test(q))return selection.before
    if(/как проверить|какой точный результат/i.test(q))return selection.expected_result
    if(/где и что/i.test(q))return selection.page+'. '+selection.change
    return ''
  }
  const targets=form.visual?.copies?.length?[form.visual.target,...form.visual.copies]:[]
  const [approved,setApproved]=useState('')
  const consent=JSON.stringify([targets,form.visual?.revision,form.after])
  const canConfirm=(!targets.length || consent===approved) && editable && !editingQuestions && (t.training || visual) && !marked && !missing.length && checks.length>0 &&
    [form.title,form.page,form.change,form.expected_result,form.before,form.after].every(s=>s.trim()) &&
    (!color || /^#[0-9a-f]{6}$/i.test(form.after))
  const dirty=editingQuestions || JSON.stringify(form)!==JSON.stringify(fields(t))
  const locked=Boolean(busy)
  const rebuild=editable && t.training && !visual && !form.anchor && !missing.length && !form.after && !!t.questions.length
  const statusText:Record<string,string>={
    draft: t.forbidden?(t.scope_clarification?.forbidden_reason || 'Запрос запрещён. Удаление, публикация и команды недоступны.'):
      missing.length?'Уточните детали у заказчика и внесите ответы ниже.':
      !canConfirm && t.training && !visual?'Ещё не определена точная правка. Уточните результат или выберите элемент на сайте.':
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
      {lines?<textarea id={key} rows={lines} {...props}/>:<input id={key} {...props}/>}
    </div>
  }
  const waitingForScope=Boolean((t as Task & {scope_extension?: ScopeExtensionState}).scope_extension?.has_pending)
  const chat=!waitingForScope && t.request_mode==='free' && !t.forbidden && (pending || t.status==='confirmed')
  const scope=targets.length>0 && <div className="scope-list">
            <strong>Одна замена в {targets.length} местах</strong>
            {targets.map(item=><div key={item}>{item.slice(0,item.lastIndexOf('/'))} · №{Number(item.split('/').at(-1))+1}</div>)}
            <label><input type="checkbox" checked={consent===approved} disabled={locked}
              onChange={e=>setApproved(e.target.checked?consent:'')}/> Разрешаю замену во всех перечисленных местах</label>
          </div>
  if(chat && !expanded){
    const recommended=t.dialogue.at(-1)?.tool
    const saveSelection=(next:Edit)=>{
      setPicking(false)
      const answers={...next.answers}
      // Only carry concrete choices from the preview into standard questions.
      if(next.visual && !t.journal.some(e=>e.kind==='questions_edited')){
        for(const q of t.questions){
          if(answers[q]?.trim())continue
          const value=/^Что именно изменить и как проверить/.test(q)?next.expected_result:suggestion(q,next)
          if(value)answers[q]=value
        }
      }
      submit('save',{...next,answers})
    }
    return <>
      <FreeChat task={t} test={home.mode==='test'} busy={busy} ready={canConfirm}
        scope={scope} pick={()=>setPicking(true)} open={toggleCard}
        confirm={preview=>submit(preview?'confirm-preview':'confirm',{...card,approved_targets:targets})} submit={submit}
        answer={message=>submit('save',{...card,answers:{...form.answers,[missing[0]]:message}})}/>
      {picking && <VisualPicker task={t} prefix={home.preview} form={form} recommended={recommended}
        close={()=>setPicking(false)} apply={saveSelection}/>}
    </>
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
          {editable && canConfirm && !visual && !fixed && <blockquote>{form.change}</blockquote>}
          {rebuild && !dirty && <button className="header-button" disabled={locked}
            onClick={()=>submit('clarify',{answers:t.answers})}>Собрать карточку заново</button>}
          <ClarifyScope task={t} busy={busy} submit={submit} openTask={openTask}/>
          {editable && !visual && !form.anchor && t.questions.length>0 && <>
            <small>{aiQuestions ? 'Вопросы уточнителя Qwen' : 'Уточнения к заявке'}
              {t.page==='Каталог' && ' · Главная страница — каталог'}
              {t.before && !fixed && ' · Кнопка «'+t.before+'»'}
            </small>
            {home.mode!=='test' && missing.length>0 && <>
              <button className="header-button" disabled={locked || dirty}
                onClick={()=>submit('questions',{})}><Bot/>{aiQuestions?'Обновить вопросы':'Уточнить с Qwen'}</button>
              {dialogue && !allQuestions && <small>Ответьте на текущий вопрос. Кнопка «Ответить и продолжить» сохранит ответ и запросит следующий вопрос у Qwen.</small>}
              <small>{dirty?'Сначала сохраните черновик или учтите ответы.':
                'Уточнитель получит сообщение, темы вопросов и сохранённые ответы. Файлы сайта останутся в кабинете.'}</small>
            </>}
            {t.helper_reply?.startsWith('Ответы учтены') && <small>{t.helper_reply}</small>}
          </>}
          {editable && dialogue && nextQuestion && t.questions.length>1 &&
            <button className="quiet" onClick={()=>setAllQuestions(!allQuestions)} disabled={locked}>
              {allQuestions?'По одному вопросу':'Все вопросы · '+t.questions.length}</button>}
          {t.questions.length>0 && editable && <div className="questions">{visibleQuestions.map(q=>
            <div key={q}><label>{t.question_labels?.[q] || q}<input value={form.answers[q]||''} placeholder="Ответ модератора"
              disabled={locked} onChange={e=>setForm({...form,answers:{...form.answers,[q]:e.target.value}})}/></label>
              {suggestion(q) && !form.answers[q]?.trim() && <button className="pick-answer" disabled={locked}
                onClick={()=>setForm({...form,answers:{...form.answers,[q]:suggestion(q)}})}>
                Вставить из карточки · {suggestion(q)}</button>}
            </div>
          )}</div>}
          {editable && (t.request_mode==='free' || aiQuestions) && !form.anchor && !visual && t.questions.length>0 &&
            <button className="header-button" disabled={locked || editingQuestions || !dirty || !Object.values(form.answers).some(a=>a.trim()) ||
              JSON.stringify({...form,answers:t.answers})!==JSON.stringify(fields(t))}
              onClick={()=>submit(dialogue && !allQuestions && missing.length?'continue':'clarify',{answers:form.answers})}>
              {dialogue && !allQuestions && missing.length?'Ответить и продолжить':'Учесть ответы в карточке'}</button>}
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
      <div className="task-header row-between">{chat?
        <button className="header-button" disabled={dirty || locked} onClick={toggleCard}>Вернуться в чат</button>:'Карточка задачи и уточнения'}
        <span className={'state '+t.status}>{names[t.status]}</span>
      </div>
      <div className="task-form">
        <ScopeExtension task={t} busy={busy} submit={submit}/>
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
          <details className="edit-questions">
            <summary>Редактировать вопросы · {t.questions.length+extra.length}</summary>
            <small>При смене вопроса нужен новый ответ. Сначала сохраните черновик.</small>
            {t.questions.map((q,i)=><div className="task-field" key={q}>
              <label>Вопрос {i+1}<textarea disabled={locked} maxLength={240} rows={2}
                value={edits[q]??t.question_labels?.[q]??q}
                onChange={e=>setEdits({...edits,[q]:e.target.value})}/></label>
            </div>)}
            {extra.map((q,i)=><div className="task-field" key={i}>
              <label>Новый вопрос {i+1}<textarea disabled={locked} maxLength={240} rows={2} value={q}
                onChange={e=>setExtra(extra.map((s,j)=>j===i?e.target.value:s))}/></label>
            </div>)}
            <button className="quiet" disabled={locked || extra.length>=12} onClick={()=>setExtra([...extra,''])}>Добавить вопрос</button>
            {editingQuestions && <button className="quiet" disabled={locked} onClick={()=>{setExtra([]);setEdits({})}}>Отменить изменения вопросов</button>}
          </details>
          {scope}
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
          {(fixed || visual || form.anchor) && <small>Страница и исходное значение должны совпадать с сайтом. Для другой цели выберите элемент заново.</small>}
          {!marked && <div className="task-row">
            {field('before',visual?'Выбранный элемент':fixed?'Было':'Текущая подпись')}
            {field('after',visual?'Новое значение':fixed?'Стало':color?'Цвет фона':'Новая подпись',color?'#FF9D24':'',form.visual?.effect==='block'?5:0)}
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
            <button className="task-submit" disabled={locked || !canConfirm} onClick={()=>submit('confirm',{...card,approved_targets:targets})}>Подтвердить карточку</button>
          </div>
          {dirty && <small>В журнал попадут сохранённые изменения.</small>}
        </> : <>
          <CardSummary card={t}/>
          {canRun && <div className="task-footer">
            <button className="header-button" disabled={locked} onClick={()=>submit('edit')}><Pencil/>Изменить карточку</button>
            <button className="task-submit" disabled={locked || waitingForScope} onClick={()=>submit('run')}>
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
