import {useState} from 'react'
import {RotateCcw, Search} from 'lucide-react'
import {byPage,search,type Draft,type Item,type Report} from './model'

function Editor({item,includeRequest,edited,update}:{
  item:Item; includeRequest:boolean; edited:boolean; update:(item?:Item)=>void
}) {
  function field(key:'title'|'request'|'change'|'before'|'after'|'result',label:string) {
    return <label>{label}
      <textarea aria-label={label} rows={key==='title'?1:Math.min(7,Math.max(2,item[key].split('\n').length))}
        value={item[key]} onChange={event=>update({...item,[key]:event.target.value})}/>
    </label>
  }
  return <div className="cr-fields">
    {field('title','Название задачи')}
    {includeRequest && field('request','Обращение заказчика')}
    {field('change','Что изменилось')}
    <div className="cr-values">{field('before','Было')}{field('after','Стало')}</div>
    {field('result','Ожидаемый результат')}
    <label>Как проверить · по одному пункту в строке
      <textarea rows={3} value={item.checks.join('\n')}
        onChange={event=>update({...item,checks:event.target.value.split('\n')})}/>
    </label>
    <button className="header-button" disabled={!edited} onClick={()=>update()}>
      <RotateCcw/>Восстановить исходный текст</button>
  </div>
}

type Props = {report:Report; draft:Draft; update:(patch:Partial<Draft>)=>void}
export function Selection({report,draft,update}:Props) {
  const [query,setQuery] = useState('')
  const [page,setPage] = useState('')
  const pages = byPage(report.items)
  const found = search(report.items,query,page)
  const chosen = new Set(draft.selected)
  function select(items:Item[]) {
    update({selected:items.map(item=>item.id)})
  }
  function toggle(id:number) {
    update({selected:chosen.has(id)?draft.selected.filter(n=>n!==id):[...draft.selected,id]})
  }
  function edit(id:number,item?:Item) {
    const edits = {...draft.edits}
    if (item) edits[id] = item
    else delete edits[id]
    update({edits})
  }
  return <div className="cr-setup">
    <div className="cr-config">
      <h2>Оформление</h2>
      <label>Заголовок отчёта
        <input value={draft.title} maxLength={150} onChange={e=>update({title:e.target.value})}/>
      </label>
      <label>Вступление
        <textarea rows={4} maxLength={600} placeholder="Коротко о главных изменениях"
          value={draft.intro} onChange={e=>update({intro:e.target.value})}/>
      </label>
      <label className="cr-check"><input type="checkbox" checked={draft.requests}
        onChange={e=>update({requests:e.target.checked})}/>Включить обращения заказчика</label>
      <p>Меняется только копия для отчёта. При закрытии обзора сайта черновик исчезнет.</p>
    </div>
    <div className="cr-list">
      <h2>Принятые задачи</h2>
      <div className="cr-filter">
        <label><Search size={16}/><input aria-label="Поиск задач" type="search" value={query}
          onChange={e=>setQuery(e.target.value)} placeholder="Номер, название, страница"/></label>
        <select aria-label="Фильтр по странице" value={page} onChange={e=>setPage(e.target.value)}>
          <option value="">Без фильтра по странице</option>
          {pages.map(([name])=><option key={name}>{name}</option>)}
        </select>
      </div>
      <div className="cr-actions">
        <button className="header-button" onClick={()=>select(report.items)}>Выбрать все</button>
        <button className="header-button" disabled={!found.length} onClick={()=>select(found)}>
          Только найденные · {found.length}</button>
        <button className="header-button" disabled={!chosen.size} onClick={()=>select([])}>Снять выбор</button>
      </div>
      {!report.items.length ? <p>Принятых правок пока нет.</p> : !found.length &&
        <p role="status">Ничего не найдено. <button className="header-button"
          onClick={()=>{setPage('');setQuery('')}}>Сбросить фильтры</button></p>}
      {byPage(found).map(([name,items])=><div className="cr-group" key={name}>
        <h3>{name} · {items.length}</h3>
        {items.map(source=>{
          const {id} = source
          const item = draft.edits[id] ?? source
          return <div className="cr-task" key={id}>
            <label className="cr-check"><input type="checkbox" checked={chosen.has(id)}
              onChange={()=>toggle(id)}/><span>№{id} · {item.title || 'Без названия'}</span></label>
            <details>
              <summary>Просьба, изменения и проверка{draft.edits[id]?' · отредактировано':''}</summary>
              <p><b>Что просили</b> · {source.request}</p>
              {!draft.requests && <small>Дословное обращение скрыто в отчёте.</small>}
              <Editor item={item} includeRequest={draft.requests} edited={!!draft.edits[id]}
                update={value=>edit(id,value)}/>
            </details>
          </div>
        })}
      </div>)}
    </div>
  </div>
}
