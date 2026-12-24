import {blockError,layouts} from '../../shared/blockText'
import {useState} from 'react'
import {api,type Layout} from '../../shared/api'

type Suggestion = {value:string} | {question:string}

export function BlockEditor({taskId,local,value,change,layout,select}:{
  layout:Layout;select:(layout:Layout)=>void
  taskId:number;local:boolean;value:string;change:(value:string)=>void
}){
  const [busy,setBusy]=useState(false)
  const [hint,setHint]=useState<Suggestion>()
  async function suggest(){
    setBusy(true)
    setHint(undefined)
    try{
      setHint(await api<Suggestion>('tasks/'+taskId+'/block-draft',{layout}))
    }catch(error){
      setHint({question:error instanceof Error?error.message:'Введите текст вручную.'})
    }finally{setBusy(false)}
  }
  return <div className="pick-details block-editor">
    <label>Формат блока
      <select disabled={busy} value={layout} onChange={e=>{setHint(undefined);select(e.target.value as Layout)}}>
        {Object.entries(layouts).map(([key,title])=><option key={key} value={key}>{title}</option>)}
      </select>
    </label>
    <h3>Текст блока</h3>
    {layout==='faq' && <p>Пишите пары «Вопрос | Ответ». Посетитель сможет раскрыть каждый ответ.</p>}
    {layout==='cards' && <p>Каждая карточка на отдельной строке в формате «Название | Описание».</p>}
    {layout==='table' && <p>Каждая строка таблицы в формате «Название | Значение».</p>}
    <p>Первая строка станет заголовком. Начните строку со звёздочки и пробела, чтобы выделить её жирным.</p>
    <textarea aria-label="Текст блока" rows={6} maxLength={800}
      placeholder={layout==='faq'?'Посещение\nГде вход? | Со стороны парка':
        layout==='cards'?'Услуги\nПрокат | Велосипеды и самокаты':
        layout==='table'?'Часы работы\nПн–Пт | 9:00–18:00\n* Сб и Вс | Выходные':
        'Часы работы\nПн–Пт 9:00–18:00\n* Сб и Вс — выходные'}
      value={value} onChange={e=>change(e.target.value)}/>
    {value && blockError(value,layout) && <p role="alert">{blockError(value,layout)}</p>}
    {local && <>
      <button type="button" className="pick-locate" disabled={busy} onClick={suggest}>{busy?'Готовим подсказку…':'Предложить текст с Qwen'}</button>
      <small>Локальная модель увидит только заявку и сохранённые ответы.</small>
      {hint && <div role="status">{'question' in hint ? <p>{hint.question}</p> : <>
        <p style={{whiteSpace:'pre-wrap'}}>{hint.value}</p>
        <button type="button" className="pick-locate" onClick={()=>{change(hint.value);setHint(undefined)}}>
          {value?'Заменить текст подсказкой':'Подставить текст'}
        </button>
      </>}</div>}
    </>}
  </div>
}
