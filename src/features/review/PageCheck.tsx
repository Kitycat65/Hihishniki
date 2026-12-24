import {useLayoutEffect, useRef, useState} from 'react'
import type {Task} from '../../shared/api'
import './PageCheck.css'

type Button = {id:string|null; href:string; title:string; label:string; color:string}
type Lesson = {id:number; price:number; title:string}
type Measurement = {
  overflow:boolean
  buttons?:Button[]
  lessons?:Lesson[]
  filtered?:Button[]
  restored?:Button[]
}
type Pair = {original:Measurement; draft:Measurement}

function isMeasurement(data:unknown):data is Measurement {
  if (!data || typeof data!=='object' || !('kind' in data) || data.kind!=='page-check' ||
      !('width' in data) || data.width!==375 || !('overflow' in data) || typeof data.overflow!=='boolean') return false
  return ['buttons','filtered','restored'].every(key=>{
    const rows = Reflect.get(data,key)
    return rows===undefined || (Array.isArray(rows) && rows.every(b=>b && (b.id===null || typeof b.id==='string') &&
      [b.href,b.title,b.label,b.color].every(value=>typeof value==='string')))
  })
}

function validLessons(rows?:Lesson[]):rows is Lesson[] {
  return Array.isArray(rows) && rows.length>0 && rows.every(row=>row && Number.isSafeInteger(row.id) &&
    Number.isFinite(row.price) && row.price>=0 && typeof row.title==='string' && row.title.trim()) &&
    new Set(rows.map(row=>row.id)).size===rows.length
}

function Finding({ok,title,detail}:{ok?:boolean; title:string; detail:string}) {
  const state = ok===undefined ? 'unavailable' : ok ? 'passed' : 'mismatch'
  return <p className={state}>
    <strong>{ok===undefined?'Недоступно · ':ok?'✓ ':'Расхождение · '}{title}</strong>
    <small>{detail}</small>
  </p>
}

function FilterCheck({original,draft}:Pair) {
  const lessons = original.lessons
  const initial = original.buttons
  const {buttons,filtered,restored} = draft
  if (!validLessons(lessons) || !validLessons(draft.lessons) ||
      lessons.length!==draft.lessons.length || lessons.some(({id,price,title},i)=>{
        const row = draft.lessons?.[i]
        return row?.id!==id || row.price!==price || row.title!==title
      })) return <Finding title="Фильтр" detail="Нет надёжных данных о занятиях и ценах."/>
  if (!initial || initial.length!==lessons.length || initial.some((b,i)=>
    b.id!==String(lessons[i].id) || b.title!==lessons[i].title || !b.href))
    return <Finding title="Фильтр" detail="Исходные карточки не удалось сопоставить с данными каталога."/>
  if (!buttons?.length) return <Finding title="Фильтр" detail="В предложении нет карточек каталога."/>
  if (!filtered || !restored)
    return <Finding title="Фильтр" detail="Не удалось включить и выключить переключатель «Бесплатно»."/>

  const free = initial.filter((_,i)=>lessons[i].price===0)
  const expected = [initial,free,initial]
  const actual = [buttons,filtered,restored]
  const counts = (steps:Button[][])=>steps.map(step=>step.length).join(' → ')
  const step = actual.findIndex((rows,i)=>rows.length!==expected[i].length || rows.some((row,j)=>{
    const target = expected[i][j]
    return row.id!==target.id || row.title!==target.title || row.href!==target.href
  }))
  const summary = 'Ожидалось '+counts(expected)+', получено '+counts(actual)+'.'
  if (step<0) return <Finding ok title="Фильтр «Бесплатно»" detail={summary+' Состав, порядок и ссылки совпали.'}/>
  const phase = ['До включения','При включении','После выключения'][step]
  const ids = (rows:Button[])=>rows.map(b=>b.id || '?').join(', ') || 'нет'
  const difference = ids(expected[step])!==ids(actual[step])
    ? 'Ожидались ID '+ids(expected[step])+', получены '+ids(actual[step])+'.'
    : 'Изменились ссылки или названия занятий.'
  return <Finding ok={false} title={'Фильтр · '+phase} detail={summary+' '+difference}/>
}

function ButtonCheck({original,draft,task}:Pair & {task:Task}) {
  const before = original.buttons, after = draft.buttons
  const color = task.operation==='color'
  if (!before?.length || !after?.length || before.some(b=>!b.href || !b.label) || !after.some(b=>b.label))
    return <Finding title="Кнопки каталога" detail="Не найдены кнопки для сравнения подписей и ссылок."/>
  const expected = color ? task.after.toUpperCase() : task.after
  const differences = before.map((b,i)=>{
    const current = after[i]
    if (!current || !current.label) return 'нет кнопки или подписи'
    if (b.href!==current.href) return 'ссылка изменилась'
    if (current.label!==(color?b.label:expected)) return 'получена подпись «'+current.label+'»'
    if (color && current.color!==expected) return 'получен фон '+current.color
    return ''
  })
  const matched = differences.filter(reason=>!reason).length
  const ok = matched===before.length && after.length===before.length
  const count = matched+' из '+before.length
  const index = differences.findIndex(Boolean)
  const issue = index<0 ? '' : ' Кнопка №'+(index+1)+' · '+differences[index]+'.'
  const total = after.length===before.length ? '' : ' Кнопок найдено '+after.length+'.'
  if (!color) return <Finding ok={ok} title={'Новые подписи и прежние ссылки · '+count}
    detail={'Ожидалась подпись «'+expected+'».'+total+issue}/>
  return <Finding ok={ok} title={'Фон, подписи и ссылки · '+count}
    detail={'Ожидался фон '+expected+'. '+(ok?'Фон совпал, подписи и адреса сохранены.':total+issue)}/>
}

export function PageCheck({left,right,task}:{left:string;right:string;task:Task}) {
  const before = useRef<HTMLIFrameElement>(null)
  const after = useRef<HTMLIFrameElement>(null)
  const [result,setResult] = useState<Pair|'timeout'>()
  useLayoutEffect(()=>{
    let original:Measurement|undefined, draft:Measurement|undefined
    function receive(event:MessageEvent) {
      if (event.origin!=='null' || !event.source) return
      const fromLeft = event.source===before.current?.contentWindow
      if (!fromLeft && event.source!==after.current?.contentWindow) return
      if (!isMeasurement(event.data)) return
      if (fromLeft) original = event.data
      else draft = event.data
      if (original && draft) {
        cleanup()
        setResult({original,draft})
      }
    }
    function cleanup() {
      window.removeEventListener('message',receive)
      clearTimeout(timer)
    }
    const timer = setTimeout(()=>{cleanup(); setResult('timeout')},10000)
    window.addEventListener('message',receive)
    return cleanup
  },[])
  const catalog = ['filter','color','label'].includes(task.operation)
  const measure = (url:string)=>url+(url.includes('?')?'&':'?')+'measure=true'+(catalog?'&check='+task.operation:'')
  return <div className="page-check" role="status" aria-live="polite">
    <h4>В браузере · 375 px</h4>
    {!result ? <>
      <div className="measure-frame" aria-hidden="true">
        <iframe ref={before} sandbox="allow-scripts" src={measure(left)} tabIndex={-1} title="Измерение исходной страницы"/>
        <iframe ref={after} sandbox="allow-scripts" src={measure(right)} tabIndex={-1} title="Измерение предложения"/>
      </div>
      <p>Проверяем страницу…</p>
    </> : result==='timeout' ? <Finding title="Время ожидания истекло" detail="За 10 секунд ответ не получен. Откройте вкладку ещё раз."/> : <>
      <p className={result.draft.overflow?'mismatch':'passed'}>{result.draft.overflow?
        'Расхождение · Есть горизонтальная прокрутка':'✓ Нет горизонтальной прокрутки'} при 375 px</p>
      {catalog && (task.operation==='filter' ? <FilterCheck {...result}/> : <ButtonCheck {...result} task={task}/>)}
    </>}
  </div>
}
