import {useState} from 'react'
import {Sparkles} from 'lucide-react'
import {api,type Layout} from './api'
import {layouts} from './blockText'

export type Choice='content'|'move'|'image'|'style'|Layout|'ask'
const names:Record<Choice,string>={content:'Текст страницы',move:'Перемещение',image:'Картинка',
  style:'Оформление',ask:'Уточнить запрос',...layouts,note:'Новый блок'}
type Page={title:string;name:string;targets:{label:string;selector:string;content?:string;canInsert?:boolean;move?:unknown}[]}

function locate(pages:Page[], text:string, tool:Choice){
  const query=text.toLowerCase()
  const matches=pages.flatMap(page=>page.targets.flatMap(item=>{
    if((tool in layouts || tool==='image') && !item.canInsert)return []
    if(tool==='move' && !item.move || tool==='content' && !item.content)return []
    const label=item.label.toLowerCase()
    const quoted=query.includes('«'+label+'»') || query.includes('"'+label+'"')
    if(!quoted && (label.length<4 || !query.includes(label)))return []
    const rank=(quoted?100:0) + (query.includes(page.name.toLowerCase())?200:0) + label.length
    return [{page:page.name,selector:item.selector,rank,label:item.label}]
  })).sort((a,b)=>b.rank-a.rank)
  return matches.length && matches[0].rank!==matches[1]?.rank ? matches[0] : undefined
}

export function ToolChoice({id,hint,local,pages,text,choose}:{
  id:number;hint:Choice;local:boolean;pages:Page[];text:string
  choose:(mode:'content'|'move'|'image'|'style'|'block',layout:Layout,location?:{page:string;selector:string})=>void
}){
  const [picked,setPicked]=useState<Choice>()
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const tool=picked || hint
  const match=tool==='ask'?undefined:locate(pages,text,tool)
  async function pick(){
    setBusy(true)
    setError('')
    try{setPicked((await api<{tool:Choice}>('tasks/'+id+'/pick-tool',{})).tool)}
    catch(e){if(e instanceof Error)setError(e.message)}
    finally{setBusy(false)}
  }
  if(!local && tool==='ask')return null
  return <div className="tool-choice">
    {local && <button disabled={busy} onClick={pick}><Sparkles size={15}/>{busy?'Подбираем…':'Подобрать с Qwen'}</button>}
    {error || (tool==='ask'? <span>{picked?'Уточните действие или выберите инструмент вручную.':'Подбор по заявке и сохранённым ответам'}</span> :
      <button onClick={()=>{
        if(tool==='content'||tool==='move'||tool==='image'||tool==='style')choose(tool,'note',match)
        else choose('block',tool,match)
      }}>{picked?'Qwen предлагает':'По заявке'} · {names[tool]}{match?' → '+match.page+' · '+match.label:''}</button>)}
  </div>
}
