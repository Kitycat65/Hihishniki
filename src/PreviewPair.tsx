import {useLayoutEffect, useRef, useState} from 'react'
import {ChevronLeft, ChevronRight, ScanLine, Link2} from 'lucide-react'
import type {Task} from './api'
import './PreviewPair.css'

type Props={task:Task;path:string;left:string;right:string;caption:string;reverse:boolean}
function post(frame:HTMLIFrameElement|null, payload:object){
  frame?.contentWindow?.postMessage({channel:'compare',...payload},'*')
}
function url(src:string){
  return src+(src.includes('?')?'&':'?')+'compare=1'
}

export function PreviewPair({task,path,left,right,caption,reverse}:Props){
  const before=useRef<HTMLIFrameElement>(null)
  const after=useRef<HTMLIFrameElement>(null)
  const [enabled,setEnabled]=useState(true)
  const [sync,setSync]=useState(true)
  const [size,setSize]=useState(0)
  const [counts,setCounts]=useState([0,0])
  const [index,setIndex]=useState(0)
  const count=Math.max(...counts)
  const selectors=task.locations?.[path] || []
  const inserted=task.visual?.effect==='block' || task.visual?.effect==='image'
  function init(side:boolean){
    const proposal=side!==reverse
    const targets=task.operation==='filter' && proposal?['#catalogFilter']:selectors
    post(side?after.current:before.current,{action:'init',selectors:targets,
      enabled,right:side,index,next:inserted && proposal})
  }
  function jump(direction:number){
    const next=(index+direction+count)%count
    setIndex(next)
    for(const ref of [before,after])post(ref.current,{action:'focus',index:next})
  }
  useLayoutEffect(()=>{
    function receive(event:MessageEvent){
      if(event.origin!=='null' || event.data?.channel!=='compare')return
      const fromLeft=event.source===before.current?.contentWindow
      if(!fromLeft && event.source!==after.current?.contentWindow)return
      const {count,ratio}=event.data
      if(Number.isInteger(count) && count>=0 && count<=1500)
        setCounts(previous=>fromLeft?[count,previous[1]]:[previous[0],count])
      if(sync && Number.isFinite(ratio) && ratio>=0 && ratio<=1)
        post(fromLeft?after.current:before.current,{action:'scroll',ratio})
    }
    window.addEventListener('message',receive)
    return ()=>window.removeEventListener('message',receive)
  },[sync])
  useLayoutEffect(()=>{
    const observer=new ResizeObserver(entries=>{
      for(const entry of entries){
        const {width,height}=entry.contentRect
        if(!width || !height)continue
        const frame=entry.target.querySelector('iframe')!
        const scale=size?Math.min(1,width/size):1
        frame.style.width=size?size+'px':'100%'
        frame.style.height=Math.floor(height/scale)+'px'
        frame.style.transform='translateX(-50%) scale('+scale+')'
      }
    })
    for(const ref of [before,after])observer.observe(ref.current!.parentElement!)
    return ()=>observer.disconnect()
  },[size])
  return <>
    <div className="pair-tools">
      <select aria-label="Ширина предпросмотра" value={size} onChange={e=>setSize(Number(e.target.value))}>
        <option value="0">По ширине</option><option value="375">Телефон · 375</option>
        <option value="768">Планшет · 768</option><option value="1280">Компьютер · 1280</option>
      </select>
      <button aria-pressed={sync} onClick={()=>setSync(!sync)}><Link2 size={15}/>Вместе</button>
      {count>0 ? <>
        <button aria-pressed={enabled} onClick={()=>{
          post(before.current,{action:'highlight',enabled:!enabled,right:false})
          post(after.current,{action:'highlight',enabled:!enabled,right:true})
          setEnabled(!enabled)
        }}><ScanLine size={15}/>Подсветка</button>
        <div>
          <button aria-label="Предыдущее изменение" disabled={count<2} onClick={()=>jump(-1)}><ChevronLeft size={16}/></button>
          <button onClick={()=>jump(0)} aria-label="Показать изменение">{index+1} из {count}</button>
          <button aria-label="Следующее изменение" disabled={count<2} onClick={()=>jump(1)}><ChevronRight size={16}/></button>
        </div>
      </>:<span>Область не найдена · проверьте код</span>}
    </div>
    <div className="result-content">
      <div className="result-column preview-column">
        <div className="result-column-title">БЫЛО · Рабочая версия</div>
        <div className="pair-viewport"><iframe ref={before} title="Сайт до изменений" sandbox="allow-scripts" src={url(left)} onLoad={()=>init(false)}/></div>
      </div>
      <div className="result-column preview-column">
        <div className="result-column-title">СТАЛО · {caption}</div>
        <div className="pair-viewport"><iframe ref={after} title="Сайт после изменений" sandbox="allow-scripts" src={url(right)} onLoad={()=>init(true)}/></div>
      </div>
    </div>
  </>
}
