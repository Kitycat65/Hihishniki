import {useLayoutEffect, useRef, useState} from 'react'
import {ChevronLeft, ChevronRight, ScanLine, Link2} from 'lucide-react'
import {selectedLessonPages,type Task} from '../../shared/api'
import { PREVIEW_SIZES, readPreviewSize, savePreviewSize, scaleFrame } from '../../shared/previewViewport'
import './PreviewPair.css'

type Props={task:Task;path:string;left:string;right:string;caption:string;reverse:boolean}
function post(frame:HTMLIFrameElement|null, payload:object){
  frame?.contentWindow?.postMessage({channel:'compare',...payload},'*')
}
function url(src:string){
  const [withoutHash, hash] = src.split('#')
  const joined = withoutHash + (withoutHash.includes('?') ? '&' : '?') + 'compare=1'
  return hash ? `${joined}#${hash}` : joined
}
function splitPreview(src:string){
  const match = src.match(/^(.*\/preview\/(?:live|staging)\/[^/]+\/)(.*)$/)
  return match ? {base: match[1], page: match[2]} : {base: '', page: src}
}
function pageFile(pageRef:string, fallback:string){
  const clean = pageRef.split(/[?#]/)[0]
  return clean || fallback
}

export function PreviewPair({task,path,left,right,caption,reverse}:Props){
  const before=useRef<HTMLIFrameElement>(null)
  const after=useRef<HTMLIFrameElement>(null)
  const [enabled,setEnabled]=useState(true)
  const [sync,setSync]=useState(true)
  const [size,setSize]=useState<number>(readPreviewSize)
  const [counts,setCounts]=useState([0,0])
  const [index,setIndex]=useState(0)
  const leftParts = splitPreview(left)
  const rightParts = splitPreview(right)
  const [leftPage,setLeftPage]=useState(leftParts.page)
  const [rightPage,setRightPage]=useState(rightParts.page)
  const leftSrc = url(leftParts.base ? leftParts.base + leftPage : left)
  const rightSrc = url(rightParts.base ? rightParts.base + rightPage : right)
  const count=Math.max(...counts)
  const lessonPages=path==='lesson.html'?selectedLessonPages(task):[]
  function showPage(ref:string){
    setIndex(0)
    setCounts([0,0])
    setLeftPage(ref)
    setRightPage(ref)
  }
  const inserted=task.visual?.effect==='block' || task.visual?.effect==='image'
  function init(side:boolean){
    const proposal=side!==reverse
    const activeRef = side ? rightPage : leftPage
    const withQuery = activeRef.split('#')[0]
    const currentFile = pageFile(activeRef, path)
    const selectors=task.locations?.[withQuery] || task.locations?.[currentFile] || []
    const targets=task.operation==='filter' && proposal && currentFile==='index.html'?['#catalogFilter']:selectors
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
      const {count,ratio,navigate}=event.data
      if(typeof navigate==='string' && navigate.length>0 && navigate.length<400){
        if(sync){
          if(navigate===leftPage && navigate===rightPage) return
          showPage(navigate)
        }else if(fromLeft){
          if(navigate===leftPage) return
          setIndex(0)
          setCounts(prev=>[0,prev[1]])
          setLeftPage(navigate)
        }else{
          if(navigate===rightPage) return
          setIndex(0)
          setCounts(prev=>[prev[0],0])
          setRightPage(navigate)
        }
        return
      }
      if(Number.isInteger(count) && count>=0 && count<=1500)
        setCounts(previous=>fromLeft?[count,previous[1]]:[previous[0],count])
      if(sync && Number.isFinite(ratio) && ratio>=0 && ratio<=1)
        post(fromLeft?after.current:before.current,{action:'scroll',ratio})
    }
    window.addEventListener('message',receive)
    return ()=>window.removeEventListener('message',receive)
  },[sync,leftPage,rightPage])
  useLayoutEffect(()=>{
    const observer=new ResizeObserver(entries=>{
      for(const entry of entries) scaleFrame(entry.target, size)
    })
    for(const ref of [before,after]) {
      const box = ref.current?.parentElement
      if (box) {
        scaleFrame(box, size)
        observer.observe(box)
      }
    }
    return ()=>observer.disconnect()
  },[size])
  return <>
    <div className="pair-tools">
      {lessonPages.length>1 && <select aria-label="Занятие для сравнения"
        value={lessonPages.includes(leftPage)?leftPage:''} onChange={event=>showPage(event.target.value)}>
        {!lessonPages.includes(leftPage) && <option value="" disabled>Выбрать занятие</option>}
        {lessonPages.map(ref=><option key={ref} value={ref}>Занятие №{ref.split('=')[1]}</option>)}
      </select>}
      <select aria-label="Ширина предпросмотра" value={size} onChange={e=>{
        const next = Number(e.target.value)
        setSize(next)
        savePreviewSize(next)
      }}>
        {PREVIEW_SIZES.map(([val,label])=><option key={val} value={val}>{label}</option>)}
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
      </>:<span>На этой странице изменений нет</span>}
    </div>
    <div className="result-content">
      <div className="result-column preview-column">
        <div className="result-column-title">БЫЛО · Рабочая версия</div>
        <div className="pair-viewport"><iframe ref={before} title="Сайт до изменений" sandbox="allow-scripts" src={leftSrc} onLoad={()=>init(false)}/></div>
      </div>
      <div className="result-column preview-column">
        <div className="result-column-title">СТАЛО · {caption}</div>
        <div className="pair-viewport"><iframe ref={after} title="Сайт после изменений" sandbox="allow-scripts" src={rightSrc} onLoad={()=>init(true)}/></div>
      </div>
    </div>
  </>
}
