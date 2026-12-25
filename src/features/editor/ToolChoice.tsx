import {useState} from 'react'
import {Sparkles} from 'lucide-react'
import {api,type Layout} from '../../shared/api'
import {locate,toolNames,type Choice,type Page} from '../../shared/toolHints'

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
    {local && <button type="button" disabled={busy} onClick={pick}><Sparkles size={15}/>{busy?'Подбираем…':'Подобрать с Qwen'}</button>}
    {error || (tool==='ask'? <span>{picked?'Уточните действие или выберите инструмент вручную.':'Подбор по заявке и сохранённым ответам'}</span> :
      <button type="button" onClick={()=>{
        if(tool==='content'||tool==='move'||tool==='image'||tool==='style')choose(tool,'note',match)
        else choose('block',tool,match)
      }}>{picked?'Qwen предлагает':'По заявке'} · {toolNames[tool]}{match?' → '+match.page+' · '+match.label:''}</button>)}
  </div>
}
