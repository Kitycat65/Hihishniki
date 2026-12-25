import { useEffect, useState } from 'react'
import FreeChat from './FreeChat'
import VisualPicker, { type PickerMode } from '../editor/VisualPicker'
import ClarifyScope from './ClarifyScope'
import DiscardTask from './DiscardTask'
import ScopeExtension from './scope-extension/ScopeExtension'
import type { ScopeExtensionState } from './scope-extension/types'
import {
  MousePointer2, ChevronRight, Bot, Clock, Eye, SendHorizontal, Undo2, Pencil, Save, ExternalLink,
  Palette, Move, Type, FileImage, Image, SquarePlus, CheckCircle2, CircleAlert, Plus, X, ClipboardCheck
} from 'lucide-react'
import { api, modelLabel, names, pagePath, previewBase, previewUrl, time, type Edit, type Home, type Task } from '../../shared/api'
import { CardSummary } from '../projects/Journal'
import { ChatPhoto } from './ChatPhoto'

const QUICK_TOOLS: readonly [PickerMode, string, typeof Palette][] = [
  ['style', 'Оформление', Palette],
  ['move', 'Перемещение', Move],
  ['content', 'Текст', Type],
  ['image', 'Картинка', FileImage],
  ['background-image', 'Фото на фон', Image],
  ['block', 'Новый блок', SquarePlus],
]
const EFFECT_TITLES: Record<string, string> = {
  background: 'Фон',
  text: 'Цвет текста',
  frame: 'Рамка',
  move: 'Перемещение',
  content: 'Текст',
  image: 'Картинка',
  'background-image': 'Фото на фон',
  block: 'Новый блок',
  label: 'Подписи кнопок',
  color: 'Цвет кнопок',
  filter: 'Фильтр',
  year: 'Год в подвале',
  typo: 'Опечатка',
  form: 'Упрощение формы',
}

function activeModeOf(form: Edit): PickerMode | undefined {
  if (form.visual) {
    const e = form.visual.effect
    if (e === 'move' || e === 'content' || e === 'image' || e === 'background-image' || e === 'block') return e
    return 'style'
  }
  if (!form.after.trim()) return undefined
  if (form.operation === 'label' || form.operation === 'filter' || form.operation === 'year' || form.operation === 'typo') {
    return form.operation
  }
  if (form.operation === 'color') return 'style'
  return undefined
}

type Props={
  expanded:boolean; toggleCard:()=>void
  task:Task; home:Home; busy:string; submit:(action:string,body?:object)=>void
  review:()=>void; undo:()=>void; journal:()=>void; openTask?:(id:number)=>void
}

function fields(t:Task):Edit {
  const {title,page,change,expected_result,acceptance_checks,answers,before,after,operation,visual,visual_edits,anchor,scope_change}=t
  return {title,page,change,expected_result,acceptance_checks,answers,before,after,operation,visual,visual_edits,anchor,scope_change}
}

export default function TaskBoard({task:t,expanded,toggleCard,home,busy,submit,review,undo,journal,openTask}:Props){
  const [form,setForm]=useState(()=>fields(t))
  const [picking,setPicking]=useState(false)
  const [pickerMode,setPickerMode]=useState<PickerMode | undefined>(undefined)
  const [manual,setManual]=useState<Edit | null>(null)
  const [newCheck,setNewCheck]=useState('')
  const [reason,setReason]=useState('')
  const [chatDraft,setChatDraft]=useState('')
  const [sitePages,setSitePages]=useState<string[]>(() =>
    t.training ? ['Каталог', 'Страница занятия', 'Запись', 'О центре'] : []
  )
  const pending=t.status==='draft'
  const editable=pending && !t.forbidden
  useEffect(()=>{
    if(!editable)return
    let active=true
    api<{pages:{name:string;title:string}[]}>('tasks/'+t.id+'/elements?unified=true')
      .then(res=>{
        if(!active || !Array.isArray(res?.pages))return
        const titles=Array.from(new Set(res.pages.map(p=>(p.title || p.name).trim()).filter(Boolean)))
        if(titles.length)setSitePages(titles)
      })
      .catch(()=>{/* keep default pages */})
    return ()=>{active=false}
  },[editable,t.id])
  const canRun=['confirmed','rejected'].includes(t.status)
  const last=t.attempts.at(-1)
  const checks=[...form.acceptance_checks, newCheck].map(s=>s.trim()).filter(Boolean)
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
    const hasEdit = Boolean(selection.visual || (selection.before.trim() && selection.after.trim()))
    const hasCardText = Boolean(selection.change.trim() || selection.expected_result.trim())
    if(marked && /на какой (?:именно )?странице/i.test(q))return selection.page
    if(marked && /какую кнопку/i.test(q) && selection.anchor?.label.startsWith('Кнопка'))return selection.anchor.label
    if(marked && /где и что/i.test(q) && selection.anchor)return `${selection.page} · ${selection.anchor.label}`
    if(!hasEdit && !hasCardText)return ''
    if(/на какой (?:именно )?странице/i.test(q))return selection.page.trim()
    if(/какую кнопку/i.test(q) && selection.before.startsWith('Кнопка'))return selection.before.trim()
    if(/какой конкретно элемент/i.test(q))return (selection.before || selection.title || selection.change).trim()
    if(/как проверить|какой точный результат|что именно изменить и как проверить/i.test(q))return (selection.expected_result || selection.change).trim()
    if(/где и что/i.test(q))return [selection.page.trim(), selection.change.trim()].filter(Boolean).join('. ')
    return ''
  }
  function autoFillAnswers(selection:Edit) {
    const nextAnswers={...selection.answers}
    if(t.journal.some(e=>e.kind==='questions_edited')) return nextAnswers
    for(const q of t.questions){
      if(nextAnswers[q]?.trim())continue
      const value=suggestion(q,selection)
      if(value)nextAnswers[q]=value
    }
    return nextAnswers
  }
  const targets = form.visual?.copies?.length
    ? [form.visual.target, ...form.visual.copies]
    : Array.from(new Set(form.visual_edits?.flatMap(e => e.visual.copies?.length ? [e.visual.target, ...e.visual.copies] : []) || []))
  const [approved,setApproved]=useState('')
  const consent=JSON.stringify([targets,form.visual?.revision,form.after])
  const boundCatalogOrPreset=Boolean(t.training && (form.anchor || structured || fixed || color || (form.operation==='label' && Boolean(t.before.trim()))))
  const hasBoundTarget=Boolean(visual || boundCatalogOrPreset)
  const canConfirm=(!targets.length || consent===approved) && editable && !editingQuestions && hasBoundTarget && !marked && !missing.length && checks.length>0 &&
    [form.title,form.page,form.change,form.expected_result,form.before,form.after].every(s=>s.trim()) &&
    (!color || /^#[0-9a-f]{6}$/i.test(form.after))
  const dirty=editingQuestions || Boolean(newCheck.trim()) || JSON.stringify(form)!==JSON.stringify(fields(t))
  const locked=Boolean(busy)
  const rebuild=editable && t.training && !visual && !form.anchor && !missing.length && !form.after && !!t.questions.length
  const statusText:Record<string,string>={
    draft: t.forbidden?(t.scope_clarification?.forbidden_reason || 'Запрос запрещён. Удаление, публикация и команды недоступны.'):
      missing.length?'Уточните детали у заказчика и внесите ответы ниже.':
      !hasBoundTarget?'Выберите элемент и тип правки в блоке «Правка на сайте» (оформление, перемещение, текст, картинка, фото на фон или новый блок).':
      !canConfirm && t.training && !visual?'Ещё не определена точная правка. Уточните результат или выберите элемент на сайте.':'Проверьте объём правки и подтвердите карточку.',
    confirmed:'Карточка подтверждена. Можно передать её агенту.',
    rejected:'Попытка возвращена. При повторном запуске агент получит ваш комментарий.',
    in_progress:'Агент готовит предложение. Рабочий сайт не меняется.',
    review:'Черновик готов. Сравните его с рабочей версией и примите решение.',
    accepted:'Правка принята. Ниже показана текущая рабочая версия сайта.',
    rolled_back:'Правка отменена. Ниже показана текущая рабочая версия сайта.',
    declined:t.decline_reason ? 'Заявка отменена. ' + t.decline_reason : 'Заявка отменена.'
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
  const discard=!t.forbidden && (pending || canRun || t.status==='review') && <DiscardTask
    busy={locked} initialReason={last?.decision==='rejected' ? last.comment : undefined}
    discard={reason=>submit('decline',{reason})}/>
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
      if((next.visual || next.visual_edits?.length) && !t.journal.some(e=>e.kind==='questions_edited')){
        for(const q of t.questions){
          if(answers[q]?.trim())continue
          const value=/^Что именно изменить и как проверить/.test(q)?next.expected_result:suggestion(q,next)
          if(value)answers[q]=value
        }
      }
      submit('save',{...next,answers})
    }
    return <>
      <FreeChat task={t} prefix={home.preview} test={home.mode==='test'} busy={busy} ready={canConfirm}
        scope={scope} discard={discard} pick={()=>setPicking(true)} open={toggleCard}
        confirm={preview=>submit(preview?'confirm-preview':'confirm',{...card,approved_targets:targets})} submit={submit}
        answer={message=>submit('save',{...card,answers:{...form.answers,[missing[0]]:message}})}/>
      {picking && <VisualPicker task={t} prefix={home.preview} form={form} recommended={recommended}
        close={()=>setPicking(false)} apply={saveSelection}/>}
    </>
  }
  const openPicker=(mode?:PickerMode)=>{
    setPickerMode(mode)
    setPicking(true)
  }
  const applyVisual=(next:Edit)=>{
    const answers=autoFillAnswers(next)
    if(!manual)setManual(form)
    setForm({...next,answers})
    setPicking(false)
    setPickerMode(undefined)
  }
  const isStrict = t.request_mode === 'strict'
  const activeMode=activeModeOf(form)
  const hasConcreteEdit=Boolean(!marked && (visual || (boundCatalogOrPreset && form.before.trim() && form.after.trim())))
  const hasSelection=Boolean(hasConcreteEdit || form.anchor)
  const activeTypeLabel=form.visual_edits?.length ? 'Правок в списке: '+form.visual_edits.length :
    form.visual ? (EFFECT_TITLES[form.visual.effect] || 'Правка')
    : hasConcreteEdit ? (EFFECT_TITLES[form.operation] || 'Правка')
    : marked ? 'Не выбрано действие' : ''
  const isHexColor=/^#[0-9a-f]{6}$/i.test(form.after.trim())
  const isImageEdit=(form.visual?.effect==='image' || form.visual?.effect==='background-image') && Boolean(form.after.trim())
  const isPixelMove=form.visual?.effect==='move'
  const effectiveAnswers=autoFillAnswers(form)
  const unresolvedQuestions=t.questions.filter(q=>!effectiveAnswers[q]?.trim())
  const coreFieldsFilled = [form.title,form.page,form.change,form.expected_result].every(s=>s.trim())
  const manualStrictReady = Boolean(isStrict && !marked && !hasBoundTarget && coreFieldsFilled)
  const hasGoal = Boolean(hasConcreteEdit || manualStrictReady)
  const fieldsFilled = hasBoundTarget
    ? [form.title,form.page,form.change,form.expected_result,form.before,form.after].every(s=>s.trim())
    : coreFieldsFilled
  const confirmReady=(!targets.length || consent===approved) && editable && !editingQuestions && hasGoal && !unresolvedQuestions.length && checks.length>0 &&
    fieldsFilled && (!color || /^#[0-9a-f]{6}$/i.test(form.after))
  const nextBlocker = !hasGoal ? (isStrict ? 'Заполните поля ТЗ справа или выберите элемент в редакторе выше' : 'Нажмите «Выбрать на сайте» или выберите тип правки выше')
    : marked ? 'Выберите, что именно сделать с этим элементом (цвет, текст или перемещение)'
    : editingQuestions ? 'Сохраните изменённые вопросы в черновик'
    : unresolvedQuestions.length ? `Ответьте на уточняющий вопрос слева (${unresolvedQuestions.length})`
    : targets.length && consent!==approved ? 'Подтвердите замену во всех выбранных местах'
    : !checks.length ? 'Заполните блок «Критерии проверки» в «Название и детали задачи»'
    : !confirmReady ? 'Проверьте обязательные поля в «Название и детали задачи»'
    : ''
  const previewPrefix = home.preview + previewBase(t.live_preview_url)
  const updateCheck=(idx:number,val:string)=>setForm({
    ...form,
    acceptance_checks: form.acceptance_checks.map((item,i)=>i===idx?val:item)
  })
  const removeCheck=(idx:number)=>setForm({
    ...form,
    acceptance_checks: form.acceptance_checks.filter((_,i)=>i!==idx)
  })
  const addCheck=()=>{
    const text=newCheck.trim()
    if(!text)return
    setForm({...form, acceptance_checks:[...form.acceptance_checks.filter(s=>s.trim()), text]})
    setNewCheck('')
  }
  const showLeftQuestions = editable && t.questions.length > 0 && (!hasGoal || unresolvedQuestions.length > 0)
  const leftQuestions = hasGoal ? visibleQuestions.filter(q => !effectiveAnswers[q]?.trim()) : visibleQuestions
  function sendStrictChat() {
    const message = chatDraft.trim()
    if (!message || locked) return
    setChatDraft('')
    submit('dialogue', { message })
  }
  const selectedPagesList = (() => {
    const raw = form.page.trim()
    if (!raw) return [] as string[]
    if (raw.toLowerCase() === 'все страницы') return sitePages
    const tokens = raw.split(/[,;]+/).map(s => s.trim().toLowerCase()).filter(Boolean)
    return sitePages.filter(title => tokens.includes(title.toLowerCase()))
  })()
  const allPagesPicked = sitePages.length > 1 && selectedPagesList.length === sitePages.length
  function togglePagePick(title: string) {
    const has = selectedPagesList.includes(title)
    const next = has
      ? selectedPagesList.filter(p => p !== title)
      : sitePages.filter(p => p === title || selectedPagesList.includes(p))
    const value = next.length === sitePages.length && sitePages.length > 1 ? 'Все страницы' : next.join(', ')
    setForm({ ...form, page: value })
  }
  function toggleAllPagesPick() {
    setForm({ ...form, page: allPagesPicked ? '' : 'Все страницы' })
  }
  return <div className="workspace workspace-active">
    <section className="chat-panel">
      <div className="discussion">
        <div className="user-message">
          <div className="message-author">Заказчик · {t.source_message_id || 'Заявка №'+t.id} · {time(t.created_at)}</div>
          <p>{t.source_message}</p>
          <ChatPhoto base={previewPrefix} path={t.request_photo}/>
        </div>
        <div className="assistant-message">
          <div className="message-author"><Bot size={16}/>ХИХИШНИКИ · Задача №{t.id}</div>
          <p>{statusText[t.status]}</p>
          {editable && canConfirm && !visual && !fixed && <blockquote>{form.change}</blockquote>}
          {rebuild && !dirty && <button className="header-button" disabled={locked}
            onClick={()=>submit('clarify',{answers:t.answers})}>Собрать карточку заново</button>}
          <ClarifyScope task={t} busy={busy} submit={submit} openTask={openTask}/>
          {editable && !visual && !form.anchor && t.questions.length>0 && <>
            <small>{aiQuestions ? `Вопросы уточнителя ${modelLabel(home.mode)}` : 'Уточнения к заявке'}
              {t.page==='Каталог' && ' · Главная страница — каталог'}
              {t.before && !fixed && ' · Кнопка «'+t.before+'»'}
            </small>
            {home.mode!=='test' && missing.length>0 && <>
              <button className="header-button" disabled={locked || dirty}
                onClick={()=>submit('questions',{})}><Bot/>{aiQuestions?'Обновить вопросы':`Уточнить с ${modelLabel(home.mode)}`}</button>
              {dialogue && !allQuestions && <small>Ответьте на текущий вопрос. Кнопка «Ответить и продолжить» сохранит ответ и запросит следующий вопрос у {modelLabel(home.mode)}.</small>}
              <small>{dirty?'Сначала сохраните черновик или учтите ответы.':
                'Уточнитель получит сообщение, темы вопросов и сохранённые ответы. Файлы сайта останутся в кабинете.'}</small>
            </>}
            {t.helper_reply?.startsWith('Ответы учтены') && <small>{t.helper_reply}</small>}
          </>}
          {editable && dialogue && nextQuestion && t.questions.length>1 &&
            <button className="quiet" onClick={()=>setAllQuestions(!allQuestions)} disabled={locked}>
              {allQuestions?'По одному вопросу':'Все вопросы · '+t.questions.length}</button>}
          {showLeftQuestions && <div className="questions">{leftQuestions.map(q=>
            <div key={q}><label>{t.question_labels?.[q] || q}<input value={form.answers[q]||''} placeholder="Ответ модератора"
              disabled={locked} onChange={e=>setForm({...form,answers:{...form.answers,[q]:e.target.value}})}/></label>
              {suggestion(q) && !form.answers[q]?.trim() && <button className="pick-answer" disabled={locked}
                onClick={()=>setForm({...form,answers:{...form.answers,[q]:suggestion(q)}})}>
                Подставить · {suggestion(q)}</button>}
            </div>
          )}</div>}
          {editable && !form.anchor && !visual && t.questions.length>0 &&
            <button type="button" className="header-button" disabled={locked || editingQuestions || !dirty || !Object.values(form.answers).some(a=>a.trim()) ||
              JSON.stringify({...form,answers:t.answers})!==JSON.stringify(fields(t))}
              onClick={()=>submit(dialogue && !allQuestions && missing.length?'continue':'clarify',{answers:form.answers})}>
              {dialogue && !allQuestions && missing.length?'Ответить и продолжить':'Учесть ответы в карточке'}</button>}
        </div>
        {isStrict && t.dialogue.map((turn,idx)=><div key={idx} className="strict-dialogue-turn">
          {turn.message && <div className="user-message">
            <div className="message-author">Модератор</div>
            <p>{turn.message}</p>
          </div>}
          {turn.response && <div className="assistant-message">
            <div className="message-author"><Bot size={16}/>{modelLabel(turn.mode || home.mode)}</div>
            <p>{turn.response}</p>
          </div>}
        </div>)}
        {last && <div className="assistant-message">
          <div className="message-author">Попытка №{last.number} · {names[last.mode]} · {time(last.created_at)}</div>
          <p>{names[last.decision]} · {last.summary}</p>
          {last.comment && <blockquote>{last.comment}</blockquote>}
          <div className="buttons">
            {t.status==='review' && <button className="result-accept" disabled={locked} onClick={review}><Eye/>Сравнить версии</button>}
            <button className="header-button" disabled={locked} onClick={journal}><Clock/>Все попытки</button>
          </div>
        </div>}
        {['accepted','rolled_back'].includes(t.status) && <>
          <div className="buttons">
            <a
              className="header-button"
              style={{ textDecoration: 'none' }}
              href={previewUrl(home.preview, t.live_preview_url, t)}
              target="_blank"
              rel="noopener noreferrer"
            >
              <ExternalLink size={15}/>Открыть сайт в новой вкладке
            </a>
          </div>
          <LivePreviewFrame src={previewUrl(home.preview,t.live_preview_url,t)}/>
        </>}
      </div>
      {editable && isStrict && <div className="strict-chat-composer">
        <textarea
          className="strict-chat-input"
          rows={2}
          maxLength={4000}
          disabled={locked}
          value={chatDraft}
          aria-label="Сообщение для ИИ-ассистента"
          placeholder={`Напишите ${modelLabel(home.mode)} для уточнения ТЗ (Enter — отправить)`}
          onChange={e=>setChatDraft(e.target.value)}
          onKeyDown={e=>{
            if (e.key === 'Enter' && !e.shiftKey && !e.repeat && !e.nativeEvent.isComposing) {
              e.preventDefault()
              sendStrictChat()
            }
          }}
        />
        <button
          type="button"
          className="strict-chat-send"
          disabled={locked || !chatDraft.trim()}
          onClick={sendStrictChat}
        >
          <SendHorizontal size={15}/>
          <span>Отправить</span>
        </button>
      </div>}
    </section>
    <section className="task-panel">
      <div className="task-header row-between">
        <div className="task-header-left">
          {chat
            ? <button type="button" className="header-button" disabled={dirty || locked} onClick={toggleCard}>Вернуться в чат</button>
            : <span>{isStrict ? 'Инженерный бланк ТЗ' : 'Карточка задачи'}</span>}
          <span className={'mode-badge ' + (isStrict ? 'is-strict' : 'is-free')}>
            {isStrict ? 'Строгое ТЗ' : 'Свободный режим'}
          </span>
        </div>
        <span className={'state '+t.status}>{names[t.status]}</span>
      </div>
      <div className="task-form">
        <ScopeExtension task={t} busy={busy} submit={submit}/>
        {editable && isStrict && <div className="strict-checklist" aria-label="Готовность строгого ТЗ">
          <span className={'strict-check-pill ' + (hasGoal ? 'is-done' : 'is-todo')}>
            {hasGoal ? <CheckCircle2 size={13}/> : <CircleAlert size={13}/>}Цель на сайте
          </span>
          <span className={'strict-check-pill ' + (fieldsFilled ? 'is-done' : 'is-todo')}>
            {fieldsFilled ? <CheckCircle2 size={13}/> : <CircleAlert size={13}/>}Поля ТЗ
          </span>
          <span className={'strict-check-pill ' + (checks.length > 0 ? 'is-done' : 'is-todo')}>
            {checks.length > 0 ? <CheckCircle2 size={13}/> : <CircleAlert size={13}/>}Критерии · {checks.length}
          </span>
          <span className={'strict-check-pill ' + (!unresolvedQuestions.length ? 'is-done' : 'is-todo')}>
            {!unresolvedQuestions.length ? <CheckCircle2 size={13}/> : <CircleAlert size={13}/>}
            {unresolvedQuestions.length ? `Вопросы · ${unresolvedQuestions.length}` : 'Вопросы закрыты'}
          </span>
        </div>}
        {editable ? <>
          {picking && <VisualPicker task={t} prefix={home.preview} form={form} initialMode={pickerMode}
            close={()=>{setPicking(false);setPickerMode(undefined)}} apply={applyVisual}/>}

          {/* Зона 1 · Правка на сайте */}
          <section className="card-section">
            <div className="card-section-head">
              <h3>Правка на сайте</h3>
              {activeTypeLabel && <span className={'card-chip '+(hasConcreteEdit?'card-chip-ready':'card-chip-warn')}>{activeTypeLabel}</span>}
            </div>

            <div className="tool-tiles" role="group" aria-label="Тип правки">
              {QUICK_TOOLS.map(([mode,label,Icon])=>(
                <button key={mode} type="button" className="tool-tile" disabled={locked}
                  aria-pressed={activeMode===mode} onClick={()=>openPicker(mode)}>
                  <Icon size={14}/><span>{label}</span>
                </button>
              ))}
            </div>

            {hasSelection ? <div className="selection-preview">
              <div className="selection-row">
                <span className="selection-key">Страница</span>
                <span className="selection-val">{form.page || '—'}</span>
              </div>
              <div className="selection-row">
                <span className="selection-key">Элемент</span>
                <span className="selection-val">{form.before || form.anchor?.label || '—'}</span>
              </div>
              {hasConcreteEdit && <div className="selection-row">
                <span className="selection-key">Станет</span>
                <span className="selection-val selection-after">
                  {isHexColor ? <><span className="color-dot" style={{backgroundColor:form.after.trim()}}/><code>{form.after.trim()}</code></>
                    : isImageEdit ? <><img className="selection-thumb" src={previewPrefix+pagePath(form.after.trim())} alt=""/><span>{form.after.trim()}</span></>
                    : isPixelMove ? <code className="coord-pill">{form.after.trim()}</code>
                    : <span>{form.after.trim()}</span>}
                </span>
              </div>}
              {!!form.visual_edits?.length && <ul className="selection-edits-list">
                {form.change.split('\n').map(s=>s.trim()).filter(Boolean).map((line,idx)=><li key={idx}>{line}</li>)}
              </ul>}
              <div className="selection-actions">
                <button type="button" className="header-button" disabled={locked} onClick={()=>openPicker(activeMode)}>
                  <MousePointer2 size={14}/>{marked ? 'Выбрать, что изменить' : 'Изменить на сайте'}
                </button>
                {manual && <button type="button" className="quiet" disabled={locked} onClick={()=>{
                  setForm({...manual,answers:form.answers});setManual(null)
                }}>Отменить</button>}
                {!manual && form.anchor && !form.scope_change && <button type="button" className="quiet" disabled={locked}
                  onClick={()=>setForm({...form,anchor:null})}>Сбросить</button>}
              </div>
            </div> : <button type="button" className="pick-launch" disabled={locked} onClick={()=>openPicker()}>
              <MousePointer2 size={18}/><span>Выбрать на сайте
                <small>Укажите элемент кликом и посмотрите примерку</small>
              </span><ChevronRight size={17}/>
            </button>}

            {scope}
            {form.scope_change && <p className="card-inline-warn">Правка отличается от исходного шаблона — сверьте с заказчиком.</p>}
          </section>

          {/* Зона 2 · Название, детали задачи и обязательные критерии проверки */}
          <section className={'card-section' + (!checks.length ? ' is-missing' : '')}>
            <details className="card-details is-standalone" open={isStrict || !checks.length || undefined}>
              <summary>
                <span>Название и детали задачи</span>
                <span className="card-details-meta">
                  <small>{form.title.trim() || 'заполнится само'}</small>
                  <span className={'card-chip ' + (checks.length > 0 ? 'card-chip-ready' : 'card-chip-warn')}>
                    {checks.length > 0 ? `Критерии · ${checks.length}` : 'Нужны критерии'}
                  </span>
                </span>
              </summary>
              <div className="card-details-body">
                <div className="task-row">
                  {field('title','Название задачи','Сформируется автоматически')}
                  <div className="task-field">
                    <label htmlFor="page">Страница<span>*</span></label>
                    <input id="page" value={form.page} placeholder={t.training?'Выберите одну или несколько страниц':'Выберите страницы сайта'}
                      required aria-label="Страница" disabled={locked}
                      onChange={e=>setForm({...form,page:e.target.value})}/>
                    {sitePages.length > 0 && <div className="page-chips" role="group" aria-label="Выбор страниц сайта">
                      {sitePages.length > 1 && (
                        <button type="button" className="page-chip" disabled={locked}
                          aria-pressed={allPagesPicked} onClick={toggleAllPagesPick}>
                          Все страницы
                        </button>
                      )}
                      {sitePages.map(title=>(
                        <button key={title} type="button" className="page-chip" disabled={locked}
                          aria-pressed={selectedPagesList.includes(title)} onClick={()=>togglePagePick(title)}>
                          {title}
                        </button>
                      ))}
                    </div>}
                  </div>
                </div>
                {field('change','Что изменить','Краткое описание правки',2)}
                {field('expected_result','Ожидаемый результат','Что увидит посетитель?',2)}
                {!marked && hasBoundTarget && !form.visual_edits?.length && <div className="task-row">
                  {field('before',visual?'Выбранный элемент':fixed?'Было':'Текущее значение')}
                  {field('after',visual?'Новое значение':fixed?'Стало':color?'Цвет фона':'Новое значение',color?'#FF9D24':'',form.visual?.effect==='block'?4:0)}
                </div>}
                {!marked && !hasBoundTarget && (
                  <p className="card-muted">
                    Выберите элемент и тип правки в блоке «Правка на сайте» выше (оформление, перемещение, текст, картинка, фото на фон или новый блок) — поля «Было» и «Стало» заполнятся автоматически.
                  </p>
                )}

                <div className={'card-subdetails criteria-subblock' + (!checks.length ? ' is-missing' : '')} aria-labelledby="criteria-section-heading">
                  <div className="card-section-head">
                    <h4 id="criteria-section-heading" className="criteria-subblock-title">
                      <ClipboardCheck size={14} aria-hidden="true"/>
                      <span>Критерии проверки</span>
                      <span className="card-required-mark" aria-hidden="true">*</span>
                    </h4>
                    <span className={'card-chip ' + (checks.length > 0 ? 'card-chip-ready' : 'card-chip-warn')}>
                      {checks.length > 0 ? `Заполнено · ${checks.length}` : 'Обязательно'}
                    </span>
                  </div>
                  {!checks.length && (
                    <p className="card-inline-warn">
                      Обязательный блок: укажите хотя бы один критерий проверки — без него подтверждение и отправка заблокированы.
                    </p>
                  )}
                  <div className="checklist-editor">
                    {form.acceptance_checks.map((item,idx)=>(
                      <div key={idx} className="checklist-row">
                        <CheckCircle2 size={14} className="icon-ok"/>
                        <input disabled={locked} aria-label={`Критерий проверки ${idx+1}`} value={item}
                          placeholder="Например: на карточке написано «500 ₽»"
                          onChange={e=>updateCheck(idx,e.target.value)}/>
                        <button type="button" className="checklist-remove" aria-label="Удалить критерий" disabled={locked}
                          onClick={()=>removeCheck(idx)}><X size={13}/></button>
                      </div>
                    ))}
                    <div className="checklist-add">
                      <input disabled={locked} aria-label="Новый критерий проверки" required={!form.acceptance_checks.some(s=>s.trim())}
                        value={newCheck} placeholder="Например: на карточке написано «500 ₽», ссылки сохранены"
                        onChange={e=>setNewCheck(e.target.value)}
                        onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();addCheck()}}}/>
                      <button type="button" className="header-button" aria-label="Добавить критерий проверки" disabled={locked || !newCheck.trim()} onClick={addCheck}>
                        <Plus size={14}/>
                      </button>
                    </div>
                  </div>
                </div>

                {t.questions.length > 0 && <div className="card-subdetails">
                  <strong>Вопросы уточнения ({t.questions.length+extra.length})</strong>
                  {t.questions.map((q,i)=><div className="task-field" key={q}>
                    <label>Вопрос {i+1}<input disabled={locked} maxLength={240}
                      value={edits[q]??t.question_labels?.[q]??q}
                      onChange={e=>setEdits({...edits,[q]:e.target.value})}/></label>
                  </div>)}
                  {extra.map((q,i)=><div className="task-field" key={i}>
                    <label>Новый вопрос {i+1}<input disabled={locked} maxLength={240} value={q}
                      onChange={e=>setExtra(extra.map((s,j)=>j===i?e.target.value:s))}/></label>
                  </div>)}
                  <div className="buttons">
                    <button type="button" className="quiet" disabled={locked || extra.length>=12} onClick={()=>setExtra([...extra,''])}>+ Добавить вопрос</button>
                    {editingQuestions && <button type="button" className="quiet" disabled={locked} onClick={()=>{setExtra([]);setEdits({})}}>Отменить правки</button>}
                  </div>
                </div>}
              </div>
            </details>
          </section>

          {nextBlocker ? <div className="card-readiness is-blocked">
            <CircleAlert size={15}/><span>{nextBlocker}</span>
          </div> : <div className="card-readiness is-ready">
            <CheckCircle2 size={15}/><span>Готово к подтверждению{t.files.length ? ` · ${t.files.join(', ')}` : ''}</span>
          </div>}

          <div className="task-footer">
            <button className="header-button" disabled={locked || !dirty} onClick={()=>submit('save',{...card,answers:effectiveAnswers})}><Save/>Сохранить</button>
            <button className="task-submit" disabled={locked || !confirmReady} onClick={()=>submit('confirm',{...card,answers:effectiveAnswers,approved_targets:targets})}>Подтвердить карточку</button>
          </div>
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
        {discard}
      </div>
    </section>
  </div>
}

function LivePreviewFrame({src}:{src:string}){
  return <div className="discussion-viewport">
    <iframe title="Рабочая версия" sandbox="allow-scripts" src={src}/>
  </div>
}