import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { BlockEditor } from './BlockEditor'
import { ToolChoice } from './ToolChoice'
import {locate,type Choice} from '../../shared/toolHints'
import { blockError,layouts } from '../../shared/blockText'
import { SquarePlus, FileImage, Move, ArrowDown, ArrowLeft, ArrowUp, RotateCcw, AlignLeft, AlignCenter, AlignRight, ArrowRight, CalendarDays, CaseSensitive, Check, Eye, ListFilter, Palette, SpellCheck, MousePointer2, PaintBucket, Pipette, Square, Type, Plus, X } from 'lucide-react'
import { api, pagePath, previewBase, uploadAsset, type Layout, type Edit, type Effect, type ImageAlign, type ImagePlacement, type Task, type VisualEdit } from '../../shared/api'
import { PREVIEW_SIZES, readPreviewSize, savePreviewSize, scaleFrame } from '../../shared/previewViewport'
import { Window } from '../review/Result'
import { createPortal } from 'react-dom'

const pixelCoords = /^Слева (-?\d{1,4})px, сверху (-?\d{1,4})px$/
const percentCoords = /^Слева (\d{1,3}\.\d{2})%, сверху (\d{1,3}\.\d{2})%$/
const coordinates = { test: (v: string) => pixelCoords.test(v) || percentCoords.test(v) }
type Bounds = {minX:number; maxX:number; minY:number; maxY:number}
type Position = {slot:number; align:number; value:string}
type Movement = Position & {menu:boolean; peers:string[]; choices:Position[]}
type Target = {canInsert?:boolean; canReplace?:boolean; move?:Movement; id:string; selector:string; label:string; kind:string; group?:string; count?:number; text?:string; content?:string; context?:string}
type Page = {name:string; title:string; targets:Target[]; lessonId?:number; lessonTitle?:string}
type Focus = 'label'|'filter'|'year'|'typo'
export type PickerMode = Focus|'block'|'image'|'background-image'|'style'|'content'|'move'
type Mode = PickerMode
type Values = Pick<Edit,'page'|'before'|'after'|'title'|'operation'|'change'|'expected_result'|'acceptance_checks'>
type Options = {layout:Layout;blockDraft?:boolean; images:string[]; revision:string; pages:Page[]; focus?:Focus; suggestion?:Focus; values?:Values}
type Catalog = Omit<Options,'layout'> & {hint:Choice;movement?:string; lessons?:{id:number;title:string}[]; tools:Record<Focus, {pages:Page[]; values:Values; error?:string}>}
const modes = [
  ['style','Оформление',Palette],['move','Перемещение',Move],['content','Текст страницы',Type],['image','Картинка',FileImage],['background-image','Фото на фон',FileImage],['block','Новый блок',SquarePlus],
  ['label','Подписи кнопок',CaseSensitive],
  ['filter','Фильтр',ListFilter],['year','Год в подвале',CalendarDays],['typo','Опечатка',SpellCheck],
] as const
const hints = {
  label:'Нажмите на любую кнопку занятия. Подпись изменится на всех карточках, ссылки сохранятся.',
  filter:'Нажмите на список занятий. Примерка покажет переключатель над списком и бесплатные занятия.',
  year:'Выберите подвал внизу страницы. Год изменится на всех четырёх страницах.',
  typo:'Выберите описание занятия. Изменится только слово с опечаткой.',
}
type Props = {recommended?:Choice;initialMode?:PickerMode;task:Task; prefix:string; form:Edit; close:()=>void; apply:(next:Edit)=>void}
const effects = [
  {id:'background', title:'Цвет фона', icon:PaintBucket},
  {id:'text', title:'Цвет текста', icon:Type},
  {id:'frame', title:'Рамка', icon:Square},
] as const
const colors = [
  ['#C2410C','Оранжевый'],['#B91C1C','Красный'],['#BE185D','Малиновый'],
  ['#6D28D9','Фиолетовый'],['#1D4ED8','Синий'],['#0369A1','Голубой'],
  ['#0F766E','Бирюзовый'],['#15803D','Зелёный'],['#FBBF24','Жёлтый'],
  ['#FFFFFF','Белый'],['#64748B','Серый'],['#111827','Графитовый'],
]
const labels = {block:'Новый блок',image:'Картинка','background-image':'Фото на фон',move:'Перемещение',content:'Текст страницы',background:'Цвет фона',text:'Цвет текста',frame:'Рамка толщиной 3 пикселя'}

function editKey(edit:VisualEdit) {
  const scope=edit.pages ? edit.pages.join('\n') : edit.all_pages?'all-pages':edit.visual.target
  return scope+':'+edit.visual.effect
}

function pageRef(page:Page) {
  return page.name+(page.lessonId?'?id='+page.lessonId:'')
}

function describeEdit(edit:VisualEdit, pages:Page[]) {
  const names=edit.pages?.map(ref=>{
    const page=pages.find(item=>pageRef(item)===ref)
    return page?.lessonTitle || page?.title || ref
  })
  const location=names ? names.length===pages.length?'Все страницы':
    names.slice(0,3).join(', ')+(names.length>3?' и ещё '+(names.length-3):'') :
    edit.all_pages?'Все страницы':edit.page+' · '+edit.before
  const value=edit.after.split('\n')[0]
  return labels[edit.visual.effect]+' · '+location+' → '+value
}

export default function VisualPicker(props:Props) {
  const [data,setData] = useState<Catalog>()
  const [error,setError] = useState('')
  const [uploading,setUploading] = useState(false)
  const id = props.task.id
  useEffect(()=>{
    let active = true
    api<Catalog>('tasks/'+id+'/elements?unified=true').then(res=>{
      if(!active)return
      if(res.tools)setData(res)
      else setError('Запущена прежняя версия сервера. Сохраните черновик, остановите запуск в Терминале через Control + C и откройте его заново.')
    })
      .catch(e=>{if(active)setError(e.message)})
    return ()=>{active=false}
  },[id])
  async function addPicture(file:File): Promise<Catalog | undefined> {
    if(uploading)return undefined
    setUploading(true)
    setError('')
    try{
      await uploadAsset(props.task.project_id,file)
      const next = await api<Catalog>('tasks/'+id+'/elements?unified=true')
      setData(next)
      return next
    }catch(error){if(error instanceof Error)setError(error.message); return undefined}
    finally{setUploading(false)}
  }
  return createPortal(<Window title="Редактор сайта" close={props.close} busy={uploading} error={error}>
    {data ? <Workbench {...props} data={data} addPicture={addPicture} uploading={uploading}/> : !error && <p className="pick-wait">Открываем сайт…</p>}
  </Window>,document.body)
}

type Library = {addPicture:(file:File)=>Promise<Catalog | undefined>; uploading:boolean}
type Carry = {page:string;selector:string}
type QueuedPreview = {
  id:string
  effect:Effect
  after:string
  layout?:Layout
  placement?:ImagePlacement
  align?:ImageAlign
  width?:number
  offset_x?:number
  offset_y?:number
  copies?:string[]
  wholePage?:boolean
}

function resolveModeTarget(
  targetPage:Page,
  nextMode:Mode,
  currentId:string | undefined,
  singleId:string | undefined,
  location?:Carry,
): Target | undefined {
  const nextFocus = nextMode==='block' || nextMode==='image' || nextMode==='background-image' || nextMode==='content' || nextMode==='style' || nextMode==='move' ? undefined : nextMode
  const nextMoving = nextMode==='move'
  const nextBg = nextMode==='background-image'
  const nextInsert = nextMode==='block' || nextMode==='image'
  const nextContent = nextMode==='content'
  const byLocation = location?.selector
    ? targetPage.targets.find(t=>t.selector===location.selector || (nextFocus==='label' && location.selector.endsWith(' > a.button')))
    : undefined
  const current = byLocation || (currentId ? targetPage.targets.find(t=>t.id===currentId) : undefined)
  if(nextBg){
    return !current || current.kind==='Изображение'
      ? targetPage.targets.find(t=>t.selector==='body')
      : current
  }
  if(nextMoving){
    return current?.move ? current : undefined
  }
  if(nextInsert){
    return current?.canInsert ? current : targetPage.targets.find(t=>t.canInsert)
  }
  if(nextContent){
    if(current && !current.count && current.content) return current
    if(current?.count){
      const singleMatch = singleId ? targetPage.targets.find(t=>t.id===singleId && !t.count && t.content) : undefined
      return singleMatch || targetPage.targets.find(t=>t.group===current.selector && !t.count && t.content)
    }
    return undefined
  }
  if(nextFocus){
    return current
  }
  return current
}

function buildQueuedPreview(edits:VisualEdit[], page:Page, base:string, skipKey:string): QueuedPreview[] {
  const ref = pageRef(page)
  const bodyId = page.targets.find(t=>t.selector==='body')?.id
  const items:QueuedPreview[] = []
  for(const edit of edits){
    if(skipKey && editKey(edit)===skipKey) continue
    const eff = edit.visual.effect
    if(edit.all_pages || edit.pages?.length){
      const appliesHere = edit.all_pages || edit.pages?.includes(ref)
      if(!appliesHere || !bodyId) continue
      items.push({
        id:bodyId,
        effect:eff,
        after:eff==='background-image' ? base+pagePath(edit.after) : edit.after,
        wholePage:true,
      })
      continue
    }
    const primaryHere = edit.visual.target.startsWith(page.name+'/')
    const copiesHere = (edit.visual.copies || []).filter(key=>key.startsWith(page.name+'/'))
    if(!primaryHere && !copiesHere.length) continue
    const primaryId = primaryHere ? edit.visual.target : copiesHere[0]
    const restCopies = primaryHere ? copiesHere : copiesHere.slice(1)
    const primaryTarget = page.targets.find(t=>t.id===primaryId)
    items.push({
      id:primaryId,
      effect:eff,
      after:eff==='image' || eff==='background-image' ? base+pagePath(edit.after) : edit.after,
      layout:edit.visual.layout,
      placement:edit.visual.placement,
      align:edit.visual.align,
      width:edit.visual.width,
      offset_x:edit.visual.offset_x,
      offset_y:edit.visual.offset_y,
      copies:restCopies.length ? restCopies : undefined,
      wholePage:primaryTarget?.selector==='body' && (eff==='background' || eff==='text' || eff==='frame' || eff==='background-image'),
    })
  }
  return items
}

function Workbench({data,...props}:Props & Library & {data:Catalog}){
  const {form,task,prefix,apply,close,addPicture,uploading} = props
  const choice=props.recommended
  const suggested=choice && choice!=='ask' && !form.visual && !form.anchor && !data.suggestion ? choice : undefined
  const specific=suggested==='style'||suggested==='content'||suggested==='image'||suggested==='move'
  const format=specific?undefined:suggested
  const text=[task.source_message,...task.dialogue.map(turn=>turn.message),...Object.values(form.answers)].join('\n')
  const initialEffect = form.visual?.effect
  const mappedSuggestion: Mode | undefined = data.suggestion === 'label' || data.suggestion === 'year' || data.suggestion === 'typo'
    ? 'content'
    : data.suggestion === 'filter'
      ? 'style'
      : undefined
  const initialMode:Mode = props.initialMode || (initialEffect ?
    initialEffect==='background' || initialEffect==='text' || initialEffect==='frame' ? 'style' : initialEffect :
    task.photo ? task.photo_effect || 'image' :
    mappedSuggestion || (specific?suggested:format?'block':'style'))
  const sitePages=data.pages.flatMap(page=>page.name==='lesson.html' && data.lessons?.length
    ? data.lessons.map(lesson=>({...page,lessonId:lesson.id,lessonTitle:lesson.title})) : [page])
  const pagesForMode=(nextMode:Mode)=>{
    const nextFocus=nextMode==='block' || nextMode==='image' || nextMode==='background-image' || nextMode==='content' || nextMode==='style' || nextMode==='move' ? undefined : nextMode
    return (nextFocus && data.tools[nextFocus]?.pages) || sitePages
  }
  const initialPages = pagesForMode(initialMode)
  const initialCarry = suggested ? locate(data.pages,text,suggested) : undefined
  const saved = form.visual?.revision===data.revision ? form.visual : undefined
  const selected = form.anchor?.revision===data.revision ? form.anchor : saved
  const initialPage = initialPages.find(p=>pageRef(p)===initialCarry?.page) ||
    initialPages.find(p=>p.name===initialCarry?.page) ||
    initialPages.find(p=>p.targets.some(t=>t.id===selected?.target)) ||
    initialPages[0]
  const initialTarget = resolveModeTarget(
    initialPage,
    initialMode,
    selected?.target,
    undefined,
    initialCarry,
  )
  const initialFocus = initialMode==='block' || initialMode==='image' || initialMode==='background-image' || initialMode==='content' || initialMode==='style' || initialMode==='move' ? undefined : initialMode
  const initialValues = initialFocus ? data.tools[initialFocus]?.values : undefined
  const savedColorEffect = saved?.effect==='background' || saved?.effect==='text' || saved?.effect==='frame' ? saved.effect : undefined

  const [layout,setLayout]=useState<Layout>(form.visual?.layout || format || 'note')
  const [mode,setMode]=useState<Mode>(initialMode)
  const [edits,setEdits]=useState<VisualEdit[]>(form.visual_edits || [])
  const [listError,setListError]=useState('')
  const [hoverQueued,setHoverQueued]=useState('')
  const started=useRef(!!form.visual_edits?.length)
  const stale=edits.some(edit=>edit.visual.revision!==data.revision)

  const [page,setPage] = useState<Page>(initialPage)
  const [ctxMenu,setCtxMenu] = useState<{target:Target; left:number; top:number} | null>(null)
  const [copies,setCopies]=useState<string[]>(saved?.effect==='content' || saved?.effect==='background-image' || savedColorEffect ? saved?.copies || [] : [])
  const [id,setId] = useState<string | undefined>(initialTarget?.id)
  const [blockText,setBlockText] = useState(saved?.effect==='block' ? form.after : '')
  const [pictureFile,setPictureFile] = useState(saved?.effect==='image' || saved?.effect==='background-image' ? form.after : task.photo || '')
  const [imgPlacement,setImgPlacement] = useState<ImagePlacement>(saved?.effect==='image' && saved.placement ? saved.placement : 'after')
  const [imgAlign,setImgAlign] = useState<ImageAlign>(saved?.effect==='image' && saved.align ? saved.align : 'left')
  const [imgWidth,setImgWidth] = useState<number>(saved?.effect==='image' && typeof saved.width==='number' ? saved.width : 100)
  const [imgOffsetX,setImgOffsetX] = useState<number>(saved?.effect==='image' && typeof saved.offset_x==='number' ? saved.offset_x : 0)
  const [imgOffsetY,setImgOffsetY] = useState<number>(saved?.effect==='image' && typeof saved.offset_y==='number' ? saved.offset_y : 0)
  const [contentText,setContentText] = useState(
    saved?.effect==='content' && saved.target===initialTarget?.id ? form.after : initialTarget?.content || ''
  )
  const [focusText,setFocusText] = useState(
    initialFocus && initialFocus===form.operation && (form.anchor || data.suggestion===initialFocus)
      ? form.after
      : initialValues?.after || ''
  )
  const [position,setPosition] = useState(initialMode==='move' && saved?.effect==='move' && saved.target===initialTarget?.id ? form.after : '')
  const [free,setFree] = useState(!position || coordinates.test(position))
  const [effect,setEffect] = useState<Effect>(savedColorEffect || 'background')
  const [color,setColor] = useState(savedColorEffect ? form.after : '')
  const [agreed,setAgreed] = useState(false)
  const [selectedPages,setSelectedPages] = useState<string[]>()
  const [lowContrast,setLowContrast] = useState(false)
  const [original,setOriginal] = useState(false)
  const [hoverCopy,setHoverCopy] = useState('')
  const [iframeLoadedPage,setIframeLoadedPage] = useState('')
  const [readyState,setReadyState] = useState<{key:string; ids:string[]}>()
  const [bounds,setBounds] = useState<Bounds>({minX:-200, maxX:1100, minY:-120, maxY:1200})
  const [viewSize,setViewSize] = useState<number>(readPreviewSize)
  const viewport = useRef<HTMLDivElement>(null)
  const frame = useRef<HTMLIFrameElement>(null)
  const toolbar = useRef<HTMLDivElement>(null)
  const single = useRef<string | undefined>(initialTarget && !initialTarget.count ? initialTarget.id : undefined)
  const contentTargetId = useRef<string | undefined>(initialMode==='content' ? initialTarget?.id : undefined)
  const lastTargetsKey = useRef('')
  const scroll = useRef(true)

  const focus=mode==='block' || mode==='image' || mode==='background-image' || mode==='content' || mode==='style' || mode==='move' ? undefined : mode
  const tool=focus && data.tools[focus]
  const pages = tool?.pages || sitePages
  const values = tool?.values
  const revision = data.revision
  const suggestion = data.suggestion
  const currentPage = pages.find(p=>pageRef(p)===pageRef(page)) || pages[0]
  const block=mode==='block'
  const pictureBackground=mode==='background-image'
  const picture=mode==='image' || pictureBackground
  const pictureEffect=pictureBackground?'background-image':'image'
  const content=mode==='content'
  const moving=mode==='move'
  const insertMode = block || (picture && !pictureBackground)
  const styleMode = mode === 'style'
  const queued = edits.length > 0
  const caption = block ? blockText : picture ? pictureFile : content ? contentText : focusText
  const setCaption = (value:string) => {
    if(block) setBlockText(value)
    else if(picture) setPictureFile(value)
    else if(content) setContentText(value)
    else setFocusText(value)
  }
  const targetsKey = `${revision}|${pageRef(currentPage)}|${mode}`
  const ready = readyState?.ids
  const readyCurrent = readyState?.key === targetsKey

  const toolError=mode==='move' && data.movement!=='free'
    ? 'Для перемещения нужен новый запуск сервера. Сохраните черновик, нажмите Control + C в Терминале и запустите кабинет заново.'
    : tool?.error && `${tool.error} Выберите другой инструмент.`

  function mergeEdit(list:VisualEdit[], next:Edit, scopedPages?:string[]): VisualEdit[] {
    if(!next.visual)return list
    const item:VisualEdit={visual:next.visual,page:next.page,before:next.before,after:next.after,pages:scopedPages}
    const baseOriginal:VisualEdit[]=form.visual && form.visual.revision===data.revision
      ? [{visual:form.visual,page:form.page,before:form.before,after:form.after}] : []
    const baseList=started.current ? list : baseOriginal
    return baseList.some(edit=>editKey(edit)===editKey(item))
      ? baseList.map(edit=>editKey(edit)===editKey(item)?item:edit) : [...baseList,item]
  }
  function addEdit(next:Edit, scopedPages?:string[]) {
    if(!next.visual)return
    const updated=mergeEdit(edits,next,scopedPages)
    if(updated.length>16){setListError('В одну карточку можно добавить до 16 правок.');return}
    started.current=true
    setEdits(updated)
    setListError('')
  }
  function applyEdits(extra?:{edit:Edit; pages?:string[]}) {
    const finalEdits = extra ? mergeEdit(edits, extra.edit, extra.pages) : edits
    if(!finalEdits.length || stale)return
    if(finalEdits.length>16){setListError('В одну карточку можно добавить до 16 правок.');return}
    const summaryPage=finalEdits.some(edit=>edit.all_pages || edit.pages?.length===sitePages.length)?'Все страницы':
      finalEdits.every(edit=>edit.page===finalEdits[0].page && (edit.pages?.length || 0)<2)?finalEdits[0].page:'Несколько страниц'
    const existingChecks = task.request_mode === 'strict'
      ? form.acceptance_checks.map(s=>s.trim()).filter(Boolean)
      : []
    apply({...form,anchor:null,visual:null,visual_edits:finalEdits,operation:'visual',scope_change:true,
      title:'Изменения сайта',page:summaryPage,before:'Выбранные элементы',after:'Правок: '+finalEdits.length,
      change:finalEdits.map(edit=>describeEdit(edit,sitePages)).join('\n'),expected_result:'На сайте видны все перечисленные правки.',
      acceptance_checks:existingChecks.length ? existingChecks : ['Проверьте перечисленные изменения на выбранных страницах.','Остальные элементы и ссылки сохранены.']})
  }
  const countForMode=(key:Mode)=>edits.filter(edit=>{
    const eff=edit.visual.effect
    if(key==='style') return eff==='background' || eff==='text' || eff==='frame'
    return eff===key
  }).length
  useEffect(()=>{
    toolbar.current?.querySelector('[aria-pressed=true]')?.scrollIntoView({inline:'nearest',block:'nearest'})
  },[mode])

  function selectMode(nextMode:Mode, location?:Carry, nextLayout?:Layout){
    const nextPages = pagesForMode(nextMode)
    const locatedPage = location?.page
      ? nextPages.find(p=>pageRef(p)===location.page) || nextPages.find(p=>p.name===location.page)
      : undefined
    const nextPage = locatedPage || nextPages.find(p=>pageRef(p)===pageRef(currentPage)) || nextPages[0]
    const pageChanged = pageRef(nextPage) !== pageRef(currentPage)
    const nextTarget = resolveModeTarget(nextPage, nextMode, id, single.current, location)
    const nextId = nextTarget?.id
    const targetChanged = nextId !== id || pageChanged

    if(nextLayout) setLayout(nextLayout)
    setMode(nextMode)
    setCtxMenu(null)
    setOriginal(false)
    setHoverCopy('')

    if(pageChanged){
      setPage(nextPage)
      setIframeLoadedPage('')
      setReadyState(undefined)
      lastTargetsKey.current = ''
      single.current = nextTarget && !nextTarget.count ? nextTarget.id : undefined
    } else if(nextTarget && !nextTarget.count){
      single.current = nextTarget.id
    }

    setId(nextId)
    if(targetChanged){
      setCopies([])
    }
    if(nextMode==='style' && nextTarget?.kind==='Изображение'){
      setEffect('frame')
    }
    if(nextMode==='move'){
      if(targetChanged){
        const queuedMove = nextId ? edits.find(e=>e.visual.effect==='move' && e.visual.target===nextId) : undefined
        const nextPos = queuedMove?.after || ''
        setPosition(nextPos)
        setFree(!nextPos || coordinates.test(nextPos))
      }
    }
    if(nextMode==='content'){
      if(nextTarget?.content && (targetChanged || contentTargetId.current !== nextTarget.id)){
        const queuedContent = edits.find(e=>e.visual.effect==='content' && (e.visual.target===nextTarget.id || e.visual.copies?.includes(nextTarget.id)))
        setContentText(queuedContent?.after ?? nextTarget.content)
        contentTargetId.current = nextTarget.id
      } else if(!nextTarget){
        contentTargetId.current = undefined
      }
    }
    const nextFocus=nextMode==='block' || nextMode==='image' || nextMode==='background-image' || nextMode==='content' || nextMode==='style' || nextMode==='move' ? undefined : nextMode
    if(nextFocus){
      setFocusText(data.tools[nextFocus]?.values?.after || '')
    }
  }

  const changedScope=focus ? focus!==suggestion || (focus==='year' && caption!==values?.after) : !!suggestion
  const replacing=!!form.change && (form.operation!==(focus || 'visual') ||
    (focus==='year' && caption!==form.after) || (form.visual && (block!==(form.visual.effect==='block') ||
      picture!==(form.visual.effect==='image' || form.visual.effect==='background-image') ||
      (picture && form.visual.effect!==pictureEffect) || moving!==(form.visual.effect==='move') || content!==(form.visual.effect==='content'))))
  const target = currentPage.targets.find(t=>t.id===id)
  const bodyTarget = currentPage.targets.find(t=>t.selector==='body')
  const canChooseWholePage = styleMode || pictureBackground
  const wholePage = canChooseWholePage && !!target && target===bodyTarget
  const scope = wholePage ? selectedPages ?? [pageRef(currentPage)] : undefined
  const canPreview = !scope || scope.includes(pageRef(currentPage))
  const group = target?.count ? target : currentPage.targets.find(t=>t.selector===target?.group)
  const supportsCopies = (content || styleMode || pictureBackground) && !!target && !wholePage && !target.count
  const matches = supportsCopies
    ? pages.filter((p,i)=>pages.findIndex(item=>item.name===p.name)===i).flatMap(p=>p.targets
        .filter(t=>{
          if(t.id===id || t.count || t.kind!==target.kind) return false
          if(styleMode && target.group) return t.group===target.group
          if(target.content) return t.content===target.content
          if(target.group) return t.group===target.group
          return t.label===target.label
        })
        .map(t=>{
          const baseLabel = (t.content || t.label || '').trim()
          const detail = t.context && !t.label.includes(t.context)
            ? `${baseLabel} · ${t.context}`
            : t.label && t.label.trim() !== (t.content || '').trim()
              ? t.label
              : t.context
                ? `${baseLabel} · ${t.context}`
                : `${t.kind} №${Number(t.id.split('/').at(-1))+1}`
          return {id:t.id,page:p.name,pageTitle:p.title,selector:t.selector,display:`${p.title} · ${detail}`}
        }))
    : []
  const selectableMatches = matches.slice(0,15).map(item=>item.id)
  const allCopiesSelected = selectableMatches.length>0 && selectableMatches.every(key=>copies.includes(key))
  const groupPeers = content && group && target && !target.count
    ? currentPage.targets.filter(t=>t.id!==id && !t.count && t.group===group.selector && t.kind===target.kind && t.content===target.content).map(t=>t.id)
    : []
  const allGroupSelected = content
    ? groupPeers.length > 0 && groupPeers.every(key=>copies.includes(key))
    : !!target?.count
  const showGroupToggle = Boolean(
    group && target && !wholePage && (
      (styleMode && ready?.includes(group.id)) ||
      (content && groupPeers.length > 0)
    )
  )
  const base = prefix+previewBase(task.live_preview_url)
  const lessonId = currentPage.lessonId ?? (task.training && currentPage.name==='lesson.html' ? 1 : undefined)
  const src = base+pagePath(currentPage.name)+'?pick=1'+(lessonId?'&id='+lessonId:'')
  const available = !!target && ready?.includes(target.id)
  const destination = free && moving && coordinates.test(position) && position!==target?.move?.value ?
    {slot:0,align:0,value:position} : target?.move?.choices.find(c=>c.value===position)
  const valid = scope?.length===0 ? false : block ? !!target?.canInsert && !blockError(caption,layout) : picture ?
    !!target && (pictureBackground ? target.kind!=='Изображение' : Boolean(target.canInsert || target.canReplace)) && data.images.includes(caption) : moving ? !!destination : content ? !!target?.content && !!caption.trim() && !/[<>]/.test(caption) && caption.trim()!==target.content.trim() :
    focus==='year' ? /^[0-9]{4}$/.test(caption) && caption!==target?.text :
    focus==='label' ? caption.trim()!==target?.text && !!caption.trim() :
    focus ? !!caption : !!color
  const needColor = !block && !picture && !moving && !focus && !content && !!target && !color
  const name = colors.find(([hex])=>hex===color)?.[1] || 'Свой цвет'
  const shade=name==='Свой цвет'?color:name.toLowerCase()
  const description = effect==='frame'?'Рамка 3 пикселя, цвет — '+shade:labels[effect]+' — '+shade

  useLayoutEffect(()=>{
    const container = viewport.current
    if(!container) return
    const update = () => scaleFrame(container, viewSize)
    update()
    const observer = new ResizeObserver(update)
    observer.observe(container)
    return () => observer.disconnect()
  },[viewSize, currentPage])

  useLayoutEffect(()=>{
    function receive(e:MessageEvent) {
      if(e.source!==frame.current?.contentWindow || e.origin!=='null' || e.data?.channel!=='visual')return
      if(typeof e.data.lowContrast==='boolean'){setLowContrast(e.data.lowContrast);return}
      if(e.data.cancel===true){close();return}
      if(e.data.bounds && typeof e.data.bounds.minX==='number'){
        setBounds(e.data.bounds)
        if(!e.data.id) return
      }
      if(e.data.contextMenu && typeof e.data.contextMenu.id==='string'){
        const ctxTarget = currentPage.targets.find(t=>t.id===e.data.contextMenu.id)
        const fRect = frame.current?.getBoundingClientRect()
        if(ctxTarget && fRect){
          const rx = e.data.contextMenu.vw ? e.data.contextMenu.x / e.data.contextMenu.vw : 0
          const ry = e.data.contextMenu.vh ? e.data.contextMenu.y / e.data.contextMenu.vh : 0
          const menuW = 240, menuH = 260
          const left = Math.max(8, Math.min(window.innerWidth - menuW - 8, Math.round(fRect.left + rx * fRect.width)))
          const top = Math.max(8, Math.min(window.innerHeight - menuH - 8, Math.round(fRect.top + ry * fRect.height)))
          setCtxMenu({target:ctxTarget, left, top})
        }
        return
      }
      if(e.data.imageOffset && typeof e.data.imageOffset.x==='number' && typeof e.data.imageOffset.y==='number'){
        setImgOffsetX(Math.round(e.data.imageOffset.x))
        setImgOffsetY(Math.round(e.data.imageOffset.y))
        setOriginal(false)
        return
      }
      if(typeof e.data.caption==='string'){
        setContentText(e.data.caption)
        setOriginal(false)
        return
      }
      if(Array.isArray(e.data.ready)){
        const readyIds = currentPage.targets.filter(t=>e.data.ready.includes(t.id)).map(t=>t.id)
        setReadyState({key:targetsKey, ids:readyIds})
        if(insertMode && (!id || !readyIds.includes(id)) && readyIds.length){
          setId(readyIds[0])
        }
        return
      }
      setCtxMenu(null)
      const item=currentPage.targets.find(t=>t.id===e.data.id && (focus || !t.count))
      if(!item || (moving && !item.move) || (pictureBackground && item.kind==='Изображение'))return
      if(moving){
        if(typeof e.data.position==='string')setPosition(free && coordinates.test(e.data.position) ? e.data.position : item.move?.choices.find(c=>c.value===e.data.position)?.value || '')
        else if(id!==item.id){
          const queuedMove = edits.find(ed=>ed.visual.effect==='move' && ed.visual.target===item.id)
          setPosition(queuedMove?.after || '')
        }
      }
      if((content || styleMode || pictureBackground) && id!==item.id){
        if(content){
          const queuedContent = edits.find(ed=>ed.visual.effect==='content' && (ed.visual.target===item.id || ed.visual.copies?.includes(item.id)))
          setContentText(queuedContent?.after ?? item.content ?? '')
          contentTargetId.current = item.id
        }
        setCopies([])
        setHoverCopy('')
      }
      single.current=item.id
      scroll.current=false
      setId(item.id)
      setOriginal(false)
      if(picture && !pictureBackground && id!==item.id){
        setImgPlacement(item.canReplace ? 'replace' : 'after')
        setImgOffsetX(0)
        setImgOffsetY(0)
      }
      if(item.kind==='Изображение')setEffect('frame')
      else if(!id)setEffect(item.kind==='Кнопка'?'background':'text')
    }
    window.addEventListener('message',receive)
    return ()=>window.removeEventListener('message',receive)
  },[currentPage,targetsKey,close,id,focus,content,styleMode,moving,free,insertMode,picture,pictureBackground,edits])

  useEffect(()=>{
    if(!ctxMenu) return
    const hide = () => setCtxMenu(null)
    const onKey = (e:KeyboardEvent) => {
      if(e.key==='Escape'){
        e.preventDefault()
        e.stopPropagation()
        setCtxMenu(null)
      }
    }
    window.addEventListener('pointerdown', hide)
    window.addEventListener('keydown', onKey, true)
    return () => {
      window.removeEventListener('pointerdown', hide)
      window.removeEventListener('keydown', onKey, true)
    }
  },[ctxMenu])

  const targetEdits = target
    ? edits.filter(edit => edit.visual.target === target.id || edit.visual.copies?.includes(target.id))
    : []
  const queuedEffectsForTarget = new Set(targetEdits.map(edit => edit.visual.effect))
  const activeHover = !original ? (hoverCopy || (hoverQueued.startsWith(currentPage.name + '/') ? hoverQueued : '')) : ''

  function changePage(next:Page) {
    setPage(next)
    setIframeLoadedPage('')
    setReadyState(undefined)
    lastTargetsKey.current = ''
    setSelectedPages(prev => (prev && !prev.includes(pageRef(next)) ? undefined : prev))
    setId(pictureBackground || wholePage ? next.targets.find(t=>t.selector==='body')?.id : undefined)
    setCopies([])
    setHoverCopy('')
    if(!wholePage)setColor('')
    setPosition('')
    contentTargetId.current = undefined
    setOriginal(false)
    single.current=undefined
  }
  function buildDraftEdit(): Edit | null {
    if(!target || !available || !valid)return null
    const answers={...form.answers}
    if(form.visual || (form.anchor && !form.scope_change)){
      const previous=form.visual?.target || form.anchor?.target
      if(previous!==target.id || form.visual?.effect!==(block?'block':picture?pictureEffect:moving?'move':content?'content':effect) || form.after!==(moving?position:block || picture?caption:content?caption.trim():color)){
        for(const q of Object.keys(answers)){
          if([form.before,form.anchor?.label,form.expected_result,form.page+'. '+form.change].includes(answers[q]) ||
            (answers[q]===form.page && form.page!==currentPage.title))delete answers[q]
        }
      }
    }
    const existingChecks = task.request_mode === 'strict'
      ? form.acceptance_checks.map(s=>s.trim()).filter(Boolean)
      : []
    const keepChecks = (defaults: string[]) => existingChecks.length ? existingChecks : defaults
    if(focus && values){
      const next:Edit={...form,answers,anchor:{revision,target:target.id,label:target.label},scope_change:changedScope,
        visual:null,operation:focus,page:values.page,before:target.text!,after:caption.trim()}
      if(form.operation!==focus || !form.change || form.before!==next.before || form.after!==next.after){
        next.title=values.title
        if(focus==='label'){
          next.change='На всех карточках каталога заменить «'+next.before+'» на «'+next.after+'».'
          next.expected_result='На каждой карточке кнопка «'+next.after+'».'
          next.acceptance_checks=keepChecks(['На всех кнопках подпись «'+next.after+'».','Адреса ссылок сохранены.'])
        }else if(focus==='year'){
          next.change='В подвале четырёх страниц заменить год '+next.before+' на '+next.after+'.'
          next.expected_result='Внизу каждой страницы указан '+next.after+' год.'
          next.acceptance_checks=keepChecks(['На всех страницах указан '+next.after+' год.','Остальной текст сохранён.'])
        }else{
          next.change=values.change
          next.expected_result=values.expected_result
          next.acceptance_checks=keepChecks(values.acceptance_checks)
        }
      }
      return next
    }
    const before=target.kind+' · '+target.label
    if(moving && target.move && destination){
      const scopeLabel=task.training && currentPage.name==='lesson.html'?'Во всех занятиях':currentPage.title
      return {...form,answers,anchor:null,scope_change:changedScope,operation:'visual',page:currentPage.title,before,after:position,
        visual:{revision,target:target.id,effect:'move'},title:'Переместить · '+target.label,
        change:before+'. '+target.move.value+' → '+position+'.',expected_result:scopeLabel+'. '+before+'. '+position+'.',
        acceptance_checks:keepChecks(['Новое место — '+position+'.','Текст и ссылки сохранены. Элементы не перекрывают друг друга.'])}
    }
    if(block){
      const heading=caption.split('\n')[0]
      return {...form,answers,anchor:null,scope_change:changedScope,operation:'visual',page:currentPage.title,before,after:caption,
        visual:{revision,target:target.id,effect:'block',layout},title:layouts[layout]+' · '+heading,
        change:'Разместить блок «'+heading+'» после «'+target.label+'». Формат — '+layouts[layout]+'.',
        expected_result:'Под выбранным элементом виден блок «'+heading+'».',
        acceptance_checks:keepChecks(['Проверьте текст и порядок строк блока.','Строки с пометкой * выделены жирным. Остальной текст сохранён.'])}
    }
    if(picture){
      const resolvedPlacement: ImagePlacement = imgPlacement === 'replace' && !target.canReplace ? 'after' : imgPlacement
      const imgOpts = pictureBackground ? (copies.length ? { copies } : {}) : {
        ...(resolvedPlacement !== 'after' ? { placement: resolvedPlacement } : {}),
        ...(imgAlign !== 'left' ? { align: imgAlign } : {}),
        ...(imgWidth < 100 ? { width: imgWidth } : {}),
        ...(imgOffsetX ? { offset_x: imgOffsetX } : {}),
        ...(imgOffsetY ? { offset_y: imgOffsetY } : {}),
      }
      const changeText = pictureBackground
        ? 'Установить '+caption+' фоном для «'+target.label+'».'
        : resolvedPlacement === 'replace'
          ? 'Заменить изображение «'+target.label+'» на '+caption+'.'
          : (resolvedPlacement === 'before' ? 'Разместить '+caption+' над «' : 'Разместить '+caption+' после «') + target.label + '».'
      const expectedText = pictureBackground
        ? 'На выбранном фоне видна фотография.'
        : resolvedPlacement === 'replace'
          ? 'На месте прежнего изображения отображается новая картинка.'
          : resolvedPlacement === 'before'
            ? 'Картинка видна над выбранным элементом.'
            : 'Картинка видна сразу под выбранным элементом.'
      return {...form,answers,anchor:null,scope_change:changedScope,operation:'visual',page:currentPage.title,before,after:caption,
        visual:{revision,target:target.id,effect:pictureEffect,...imgOpts},title:labels[pictureEffect]+' · '+target.label,
        change:changeText,
        expected_result:expectedText,
        acceptance_checks:keepChecks([pictureBackground?'Фото заполняет фон, текст остаётся читаемым.':'Изображение видно целиком.','Текст и ссылки сохранены.'])}
    }
    if(content){
      const after=caption.trim()
      return {...form,answers,anchor:null,scope_change:changedScope,operation:'visual',page:currentPage.title,before,after,
        visual:{revision,target:target.id,effect:'content',...(copies.length?{copies}:{})},title:'Изменить текст · '+target.label,
        change:before+'. Заменить текст на «'+after+'».',expected_result:'На странице виден текст «'+after+'».',
        acceptance_checks:keepChecks([copies.length?'Проверить все места замены · '+(copies.length+1):'Изменён только выбранный текст.','Ссылки и оформление сохранены.'])}
    }
    if(!color){
      return {...form,answers,page:currentPage.title,anchor:{revision,target:target.id,label:before}}
    }
    const change=before+'. '+description+(copies.length?` (${copies.length+1} мест)`:'')+'.'
    const resultScope=task.training && currentPage.name==='lesson.html'?'На всех страницах занятий':currentPage.title
    return {...form,answers,scope_change:changedScope,anchor:null,
      visual:{revision,target:target.id,effect,...(copies.length?{copies}:{})},operation:'visual',
      page:currentPage.title,before,after:color,title:labels[effect]+' · '+target.label,
      change,expected_result:resultScope+'. '+description+'. '+(effect==='frame'?'Рамка видна по всему контуру.':'Текст легко читается.'),
      acceptance_checks:keepChecks([
        copies.length?`${description} · проверить все выбранные места (${copies.length+1}).`:description+'.',
        'Остальные элементы, текст и адреса ссылок сохранены.',
      ])}
  }
  const pendingDraft = !focus && !original ? buildDraftEdit() : null
  const pendingItem: VisualEdit | null = pendingDraft?.visual
    ? {visual: pendingDraft.visual, page: pendingDraft.page, before: pendingDraft.before, after: pendingDraft.after, pages: scope}
    : null
  const transferCount = edits.length + (pendingItem && !edits.some(e => editKey(e) === editKey(pendingItem)) ? 1 : 0)
  const activeSkipKey = !original && canPreview
    ? (pendingItem ? editKey(pendingItem) : (content && target?.content ? target.id + ':content' : ''))
    : ''

  useEffect(()=>{
    if(iframeLoadedPage !== pageRef(currentPage))return
    const needsTargets = lastTargetsKey.current !== targetsKey
    if(needsTargets) lastTargetsKey.current = targetsKey
    const queuedIds = Array.from(new Set(
      edits.flatMap(edit => [edit.visual.target, ...(edit.visual.copies || [])])
        .filter(key => key.startsWith(currentPage.name + '/'))
    ))
    const queuedPreview = original ? [] : buildQueuedPreview(edits, currentPage, base, activeSkipKey)
    const resolvedImgPlacement: ImagePlacement = imgPlacement === 'replace' && !target?.canReplace ? 'after' : imgPlacement
    frame.current?.contentWindow?.postMessage({
      channel:'visual',
      ...(needsTargets ? {targets:currentPage.targets, focus, moving, insertOnly:insertMode, allowReplaceImage: picture && !pictureBackground} : {}),
      id,effect,
      copies: content || styleMode || pictureBackground ? copies : [],
      queuedIds,queuedPreview,hoverCopy:activeHover,free,position,original,wholePage,
      color:original || !canPreview || block || picture || content || moving?'':color,
      scroll:scroll.current,
      preview:original || !canPreview ? null : block && valid ? {operation:'block',after:caption,layout} : picture && valid ?
        {
          operation:pictureEffect,
          after:base+pagePath(caption),
          ...(pictureBackground ? {} : {
            placement: resolvedImgPlacement,
            align: imgAlign,
            width: imgWidth,
            offset_x: imgOffsetX,
            offset_y: imgOffsetY,
          }),
        } : content && target?.content ?
        {operation:'content',before:target.content,after:caption} :
        focus ? {operation:focus,before:target?.text,after:caption.trim()} : null,
    },'*')
    scroll.current=false
  },[iframeLoadedPage,targetsKey,currentPage,id,color,effect,original,focus,caption,target,content,styleMode,moving,free,position,base,block,picture,pictureBackground,pictureEffect,valid,layout,copies,activeHover,edits,wholePage,canPreview,insertMode,activeSkipKey,imgPlacement,imgAlign,imgWidth,imgOffsetX,imgOffsetY])

  function commit(addToList = false){
    const next = buildDraftEdit()
    if(!next)return
    if(!addToList && replacing && !agreed)return
    if(addToList) addEdit(next, scope)
    else if(scope && next.visual) applyEdits({edit: next, pages: scope})
    else apply({...next, visual_edits: []})
  }
  function transferQueued(){
    if(pendingDraft?.visual){
      applyEdits({edit: pendingDraft, pages: scope})
      return
    }
    applyEdits()
  }
  const listAction=edits.length>0 && <button type="button" className="task-submit"
    disabled={stale || uploading} onClick={()=>applyEdits()}>
    Перенести список в карточку ({edits.length}) <ArrowRight size={16}/>
  </button>
  const groupToggle = showGroupToggle && group ? <div className="pick-toggle">
    <button type="button" aria-pressed={!allGroupSelected} onClick={()=>{
      setOriginal(false)
      setHoverCopy('')
      if(content){
        setCopies([])
      }else{
        const first=currentPage.targets.find(t=>t.group===group.selector)
        scroll.current=true
        setCopies([])
        setId(single.current || first?.id)
      }
    }}>Одна карточка</button>
    <button type="button" aria-pressed={allGroupSelected} onClick={()=>{
      setOriginal(false)
      setHoverCopy('')
      if(content){
        setCopies(groupPeers.slice(0,15))
      }else{
        setCopies([])
        setId(group.id)
      }
    }}>Все {content ? groupPeers.length + 1 : group.count}</button>
  </div> : null

  const copiesPanel = matches.length>0 ? <details className="copies" open={copies.length>0 || undefined}>
    <summary>Ещё совпадений · {matches.length}{copies.length>0 ? ` (выбрано ${copies.length})` : ''}</summary>
    <p>Выберите до 15 похожих элементов. Наведите на пункт, чтобы подсветить его на странице.</p>
    <div className="copies-actions">
      <button type="button" className="header-button"
        onClick={()=>{
          setOriginal(false)
          setCopies(allCopiesSelected ? [] : selectableMatches)
        }}>
        {allCopiesSelected ? 'Снять все' : `Выбрать все (${selectableMatches.length})`}
      </button>
      {copies.length>0 && !allCopiesSelected && <button type="button" className="quiet"
        onClick={()=>{setOriginal(false);setCopies([])}}>
        Снять ({copies.length})
      </button>}
    </div>
    {matches.map(item=>{
      const checked = copies.includes(item.id)
      const hovered = hoverCopy===item.id
      return <label key={item.id} title={item.selector}
        className={checked ? 'copy-item is-checked' : 'copy-item'}
        style={{
          borderColor: hovered
            ? 'var(--theme-accent, #f58210)'
            : checked
              ? 'var(--theme-accent-border, #f58210)'
              : 'var(--theme-border, rgba(255,157,36,.28))',
          background: hovered
            ? 'var(--theme-surface-hover, rgba(245,130,16,.16))'
            : checked
              ? 'var(--theme-accent-soft, rgba(245,130,16,.12))'
              : 'var(--theme-surface-soft, transparent)',
          color: 'var(--theme-text, inherit)',
        }}
        onMouseEnter={()=>{if(item.page===currentPage.name)setHoverCopy(item.id)}}
        onMouseLeave={()=>setHoverCopy(cur=>cur===item.id?'':cur)}
        onFocus={()=>{if(item.page===currentPage.name)setHoverCopy(item.id)}}
        onBlur={()=>setHoverCopy(cur=>cur===item.id?'':cur)}>
        <input type="checkbox" checked={checked} disabled={copies.length>=15 && !checked}
          onChange={e=>{setOriginal(false);setCopies(e.target.checked?[...copies,item.id]:copies.filter(key=>key!==item.id))}}/>
        <span>{item.display}</span>
      </label>
    })}
  </details> : null
  return <>
    {!props.initialMode && !task.photo && !form.visual && !form.anchor && !data.suggestion && !uploading &&
      <ToolChoice id={task.id} pages={data.pages} hint={choice || data.hint || 'ask'} local={!!data.blockDraft}
        text={text}
        choose={(next,nextFormat,location)=>selectMode(next,location,nextFormat)}/>}
    <div ref={toolbar} className="editor-tools" role="group" aria-label="Инструменты редактора">
      {modes.filter(([key])=>['style','move','content','image','background-image','block'].includes(key)).map(([key,title,Icon])=>{
        const count = countForMode(key)
        return <button key={key} type="button" disabled={uploading} aria-pressed={mode===key}
          className={count>0 ? 'has-queued' : undefined}
          onClick={()=>selectMode(key)}>
          <Icon size={16}/>{title}
          {count>0 && <span className="editor-tool-badge" aria-label={`В списке: ${count}`}>{count}</span>}
        </button>
      })}
    </div>
    {(edits.length>0 || listError) && <section className="editor-edit-list" aria-label="Список правок">
      {edits.length>0 && <>
        <div className="editor-edit-list-bar">
          <strong className="editor-edit-list-head">В списке правок</strong>
          <span className="editor-edit-count"><Check size={12} aria-hidden="true"/>Добавлено · {edits.length}</span>
        </div>
        <ul>{edits.map((edit,i)=>{
          const isHex = /^#[0-9a-f]{6}$/i.test(edit.after.trim())
          return <li key={editKey(edit)} className="editor-edit-item"
            onMouseEnter={()=>setHoverQueued(edit.visual.target)}
            onMouseLeave={()=>setHoverQueued(cur=>cur===edit.visual.target?'':cur)}>
            <span className="editor-edit-status" aria-hidden="true"><Check size={12}/></span>
            {isHex && <span className="editor-edit-swatch" style={{backgroundColor:edit.after.trim()}} aria-hidden="true"/>}
            <span className="editor-edit-text" title={describeEdit(edit,sitePages)}>{describeEdit(edit,sitePages)}</span>
            <button type="button" className="header-button" aria-label={'Убрать правку '+(i+1)}
              onClick={()=>{setEdits(items=>items.filter((_,index)=>index!==i));setListError('');setHoverQueued('')}}><X size={14}/></button>
          </li>
        })}</ul>
      </>}
      {(stale || listError) && <p role="alert" className="pick-warning">
        {stale?'Сайт изменился. Уберите устаревшие правки и выберите элементы заново.':listError}</p>}
    </section>}
    {toolError && <div className="pick-layout">
      <p className="pick-wait">{toolError}</p>
      {listAction && <aside className="pick-panel"><div className="pick-bottom">{listAction}</div></aside>}
    </div>}
    <div className="pick-layout" style={toolError ? {display:'none'} : undefined}>
      <div className="pick-canvas">
        <div className="pick-bar">
          <div className="pick-bar-controls">
            <label>Страница
              <select aria-label="Страница сайта" value={pageRef(currentPage)} onChange={e=>changePage(pages[e.target.selectedIndex])}>
                {pages.map(p=><option key={pageRef(p)} value={pageRef(p)}>{p.lessonTitle ? 'Занятие · '+p.lessonTitle : p.title}</option>)}
              </select>
            </label>
            <label>Окно
              <select aria-label="Ширина предпросмотра" value={viewSize} onChange={e=>{
                const next = Number(e.target.value)
                setViewSize(next)
                savePreviewSize(next)
              }}>
                {PREVIEW_SIZES.map(([val,label])=><option key={val} value={val}>{label}</option>)}
              </select>
            </label>
          </div>
          <button disabled={!queued && (!target || !valid || (!block && !picture && !moving && !focus && !content && !color))} aria-pressed={original} onClick={()=>setOriginal(!original)}>
            <Eye size={16}/>{original?'Вернуть примерку':'Показать оригинал'}
          </button>
        </div>
        {!ready && <span className="pick-wait pick-loading" role="status">Готовим страницу для выбора…</span>}
        <div className="pick-viewport" ref={viewport}>
          <iframe style={{visibility:ready?'visible':'hidden'}} ref={frame} key={pageRef(currentPage)} title="Выбор элемента" sandbox="allow-scripts" src={src}
            onLoad={()=>{
              if(viewport.current) scaleFrame(viewport.current, viewSize)
              lastTargetsKey.current = ''
              setIframeLoadedPage(pageRef(currentPage))
            }}/>
        </div>
        {ctxMenu && <div className="pick-context-menu" role="menu" style={{left:ctxMenu.left, top:ctxMenu.top}}
          onPointerDown={e=>e.stopPropagation()}>
          <div className="pick-context-head">
            <small>{ctxMenu.target.kind}</small>
            <strong>{ctxMenu.target.label}</strong>
          </div>
          {([
            ['style', 'Изменить цвет / рамку', Palette, true],
            ['content', 'Редактировать текст', Type, Boolean(ctxMenu.target.content)],
            ['move', 'Переместить элемент', Move, Boolean(ctxMenu.target.move)],
            ['block', 'Вставить блок ниже', SquarePlus, Boolean(ctxMenu.target.canInsert)],
            ['image', 'Вставить картинку ниже', FileImage, Boolean(ctxMenu.target.canInsert)],
          ] as const).map(([actionMode, actionLabel, Icon, allowed])=>(
            <button key={actionMode} type="button" role="menuitem" disabled={!allowed}
              onClick={()=>{
                const chosen = ctxMenu.target
                selectMode(actionMode, {page:pageRef(currentPage), selector:chosen.selector})
              }}>
              <Icon size={15}/><span>{actionLabel}</span>
            </button>
          ))}
        </div>}
      </div>
      <aside className="pick-panel">
        <div className="pick-options">
          {moving && <div className="pick-toggle move-switch">
            {[true,false].map(flag=><button key={String(flag)} aria-pressed={flag===free} onClick={()=>{
              if(flag!==free){setFree(flag);setOriginal(false);setPosition('')}
            }}>{flag?'По странице':'Внутри блока'}</button>)}
          </div>}
          <h3><MousePointer2 size={17}/> {target?'Выбранный элемент':'Выберите элемент'}</h3>
          {canChooseWholePage && bodyTarget && !wholePage && <button type="button" className="header-button"
            onClick={()=>{setId(bodyTarget.id);setEffect('background');setOriginal(false)}}>Выбрать всю страницу</button>}
          {scope && pages.length>1 && <details className="editor-page-scope">
            <summary>{scope.length===pages.length ? `На всех страницах · ${pages.length}` : !selectedPages
              ? `Страницы применения · 1 из ${pages.length}` : `Выбрано страниц · ${scope.length} из ${pages.length}`}</summary>
            <div className="editor-page-scope-options">
              <label><input type="checkbox" checked={scope.length===pages.length}
                onChange={e=>setSelectedPages(e.target.checked ? pages.map(pageRef) : [])}/>Выбрать все</label>
              {pages.map(item=>{
                const ref=pageRef(item)
                return <label key={ref}><input type="checkbox" checked={scope.includes(ref)} onChange={e=>{
                  setSelectedPages(e.target.checked ? pages.map(pageRef).filter(value=>value===ref || scope.includes(value)) : scope.filter(value=>value!==ref))
                }}/>{item.lessonTitle || item.title}</label>
              })}
            </div>
          </details>}
          {focus && <p>{hints[focus]}</p>}
          {focus && ready?.length===1 && !target && <button className="pick-locate"
            onClick={()=>{scroll.current=true;setId(ready[0])}}>Выделить на странице</button>}
          {picture && <div className="picture-upload">
            <p>{pictureBackground?'Выберите изображение для фона страницы или нажмите на нужный элемент.':'Нажмите на блок или существующую картинку на странице — можно вставить над/под блоком, заменить фото и перетащить мышкой.'}</p>
            <label className="upload-site-button">
              <FileImage size={16}/>{uploading?'Загружаем…':'Добавить изображение'}
              <input type="file" hidden accept=".jpg,.jpeg,.png,.gif,.webp,.svg" disabled={uploading} onChange={async event=>{
                const file=event.target.files?.[0]
                event.target.value=''
                if(!file)return
                const next = await addPicture(file)
                if(next){
                  const validIds = new Set(next.pages.flatMap(p=>p.targets.map(t=>t.id)))
                  setEdits(prev=>prev.map(edit=>
                    validIds.has(edit.visual.target)
                      ? {...edit, visual:{...edit.visual, revision: next.revision}}
                      : edit
                  ))
                }
              }}/>
            </label>
            <p>До 4 МБ. Файл сразу сохранится в библиотеке сайта. Страница изменится только после приёмки.</p>
          </div>}
          {block && !target && <p>Нажмите на заголовок или абзац. Сразу под ним появится новый блок.</p>}
          {content && !target && <p>Выберите заголовок, кнопку, ссылку или абзац на странице, чтобы изменить текст.</p>}
          {moving && !target && <div className="move-intro">
            <Move size={26}/><strong>Перетащите элемент</strong>
            <p>Зажмите мышью кнопку, текст или ссылку в пунктирной рамке. {free?'Отпустите в любой точке страницы. Для прокрутки подведите курсор к верхнему или нижнему краю.':'Отпустите на новом месте внутри блока.'}</p>
            <p>{free?'Проверьте, чтобы элемент не перекрывал текст и кнопки.':'Можно также нажать на элемент и выбрать место здесь.'}</p>
          </div>}
          {moving && task.training && currentPage.name==='lesson.html' && <p className="pick-warning">Общий шаблон. Изменение увидят во всех занятиях.</p>}
          {!block && !picture && !moving && !focus && !content && !target && <p>Нажмите на кнопку, заголовок, ссылку или текст прямо на странице. В этом режиме ссылки не открываются.</p>}
          {(form.visual || form.anchor) && !selected && <p className="pick-warning">Сайт изменился. Укажите элемент заново.</p>}
          {readyCurrent && (!ready?.length || (target && !available)) && <p className="pick-warning">Не удалось найти элемент. Обновите страницу или выберите другой.</p>}
          {target && <>
            <div className={'pick-name' + (targetEdits.length ? ' is-queued' : '')}>
              <small>{target.kind}</small>
              {target.label}
              {targetEdits.length > 0 && <div className="pick-queued-badges">
                {targetEdits.map(edit => (
                  <span key={editKey(edit)} className="pick-queued-badge">
                    <Check size={11} aria-hidden="true"/>
                    {labels[edit.visual.effect] || edit.visual.effect}
                  </span>
                ))}
              </div>}
            </div>
            {block ? target.canInsert ? <BlockEditor layout={layout} select={next=>{setLayout(next);setOriginal(false)}} taskId={task.id} local={!!data.blockDraft} value={caption}
              change={value=>{setCaption(value);setOriginal(false)}}/> :
              <p className="pick-warning">Для вставки выберите простой заголовок или абзац без вложенных элементов.</p> :
            picture ? (pictureBackground || target.canInsert || target.canReplace) ? data.images.length ? <>
              <h3>Выберите картинку</h3>
              <div className="photos">
                {data.images.map(file=><button key={file} aria-pressed={file===caption}
                  onClick={()=>{setCaption(file);setOriginal(false)}}>
                  <img src={base+pagePath(file)} alt="" loading="lazy"/>{file.split('/').at(-1)}
                </button>)}
              </div>
              {pictureBackground && copiesPanel}
              {!pictureBackground && <div className="image-placement-panel">
                <h3>Расположение</h3>
                <div className="pick-toggle" role="group" aria-label="Позиция картинки">
                  <button type="button" aria-pressed={imgPlacement==='before'} onClick={()=>{setImgPlacement('before');setOriginal(false)}}>Над блоком</button>
                  <button type="button" aria-pressed={imgPlacement==='after' || (imgPlacement==='replace' && !target.canReplace)} onClick={()=>{setImgPlacement('after');setOriginal(false)}}>Под блоком</button>
                  {target.canReplace && <button type="button" aria-pressed={imgPlacement==='replace'} onClick={()=>{setImgPlacement('replace');setOriginal(false)}}>Заменить</button>}
                </div>
                <div className="pick-toggle" role="group" aria-label="Выравнивание картинки">
                  <button type="button" aria-pressed={imgAlign==='left'} onClick={()=>{setImgAlign('left');setOriginal(false)}}><AlignLeft size={14}/>Слева</button>
                  <button type="button" aria-pressed={imgAlign==='center'} onClick={()=>{setImgAlign('center');setOriginal(false)}}><AlignCenter size={14}/>Центр</button>
                  <button type="button" aria-pressed={imgAlign==='right'} onClick={()=>{setImgAlign('right');setOriginal(false)}}><AlignRight size={14}/>Справа</button>
                </div>
                <label className="image-width-control">
                  <span>Ширина · <strong>{imgWidth}%</strong></span>
                  <input type="range" min={20} max={100} step={5} value={imgWidth}
                    onChange={e=>{setImgWidth(Number(e.target.value));setOriginal(false)}}/>
                </label>
                <div className="image-offset-info">
                  <small>Сдвиг: X {imgOffsetX}px, Y {imgOffsetY}px · можно перетащить картинку мышкой на превью</small>
                  {(imgOffsetX!==0 || imgOffsetY!==0) && <button type="button" className="move-reset"
                    onClick={()=>{setImgOffsetX(0);setImgOffsetY(0);setOriginal(false)}}><RotateCcw size={13}/>Сбросить сдвиг</button>}
                </div>
              </div>}
            </> : <p className="pick-warning">Добавьте первую картинку в библиотеку.</p> : <p className="pick-warning">Здесь нельзя вставить картинку. Выберите заголовок, абзац или существующую картинку.</p> :
            moving && target.move ? <MovePanel free={free} move={target.move} bounds={bounds} destination={destination} place={value=>{
              setPosition(value)
              setOriginal(false)
            }}/> : content ? <div className="pick-details">
              {target.content ? <>
                {groupToggle}
                <h3>Новый текст</h3>
                <textarea rows={4} maxLength={400} aria-label="Новый текст" value={caption}
                  onChange={e=>{setCaption(e.target.value);setOriginal(false)}}/>
                <p>Можно печатать прямо по тексту на странице или здесь. До 400 символов, без HTML.</p>
                {copiesPanel}</> :
                <p>У элемента нет отдельного текста в HTML. Выберите другой элемент на странице.</p>}
            </div> : focus ? <div className="pick-details">
              <h3>Было</h3>
              <p>{target.text}</p>
              <h3>Станет</h3>
              {focus==='year' ? <input aria-label="Новый год" value={caption} maxLength={4} inputMode="numeric"
                onChange={e=>{setCaption(e.target.value);setOriginal(false)}}/> : focus==='label' ? <input aria-label="Подпись в примерке" value={caption}
                maxLength={80} onChange={e=>{setCaption(e.target.value);setOriginal(false)}}/> : <p>{caption}</p>}
              {focus==='filter' && <p>В примере фильтр включён. На сайте его можно будет выключить.</p>}
              {focus==='label' && !valid && <p className="pick-warning">Укажите новую подпись.</p>}
            </div> : <>
            {groupToggle}
            {copiesPanel}
            {task.training && currentPage.name==='lesson.html' && !wholePage && <p className="pick-warning">Общий шаблон. Оформление элемента изменится у всех занятий.</p>}
            <h3>Что перекрасить</h3>
            <div className="pick-effects">
              {effects.map(({id:key,title,icon:Icon})=>{
                const already = queuedEffectsForTarget.has(key)
                return <button key={key} type="button" aria-pressed={key===effect}
                  className={already ? 'is-queued' : undefined}
                  disabled={target.kind==='Изображение' && key!=='frame'}
                  onClick={()=>{setEffect(key);setOriginal(false)}}>
                  <Icon size={18}/>
                  <span>{wholePage && key==='frame'?'Контур':title}</span>
                  {already && <span className="pick-effect-queued" title="Уже добавлено в список"><Check size={11}/></span>}
                </button>
              })}
            </div>
            <h3>Цвет <small>{color && name}</small></h3>
            <div className="pick-palette">
              {colors.map(([hex,title])=><button key={hex} title={title} aria-label={title} aria-pressed={color===hex}
                style={{backgroundColor:hex}} onClick={()=>{setColor(hex);setOriginal(false)}}>
                {color===hex && <Check size={18}/>}</button>)}
            </div>
            {color && !original && lowContrast && <p role="status" className="pick-warning">
              Текст может быть трудно прочитать. Попробуйте другой цвет.</p>}
            <label className="pick-custom"><Pipette size={16}/>Свой цвет
              <input aria-label="Свой цвет" type="color" value={color || '#ff9d24'}
                onChange={e=>{setColor(e.target.value.toUpperCase());setOriginal(false)}}/>
            </label>
            </>}
            {original && <p className="pick-warning">Показан оригинал. Верните примерку, чтобы перенести её в карточку.</p>}
          </>}
        </div>
        <div className="pick-bottom">
          {replacing && !queued && !wholePage ? <label className="pick-agree"><input type="checkbox" checked={agreed}
            onChange={e=>setAgreed(e.target.checked)}/>Заменить текущую правку в карточке. Исходное сообщение сохранится.</label> :
            needColor ?
            <p>Выберите цвет выше — примерка сразу появится на сайте.</p> :
            <p>Примерка видна только здесь. {focus?'Перед запуском проверьте карточку.':'Проверьте результат перед переносом.'}</p>}
          {!focus && <button type="button" className="header-button"
            disabled={uploading || !valid || !available || original} onClick={()=>commit(true)}>
            <Plus size={16}/>Добавить в список
          </button>}
          {queued && <button type="button" className="task-submit"
            disabled={stale || uploading} onClick={transferQueued}>
            Перенести в карточку ({transferCount}) <ArrowRight size={16}/>
          </button>}
          {!queued && <button type="button" className="task-submit"
            disabled={uploading || !valid || !available || original || (!wholePage && !!replacing && !agreed)} onClick={()=>commit()}>
            {needColor ? 'Сначала выберите цвет' : 'Перенести в карточку'} <ArrowRight/>
          </button>}
        </div>
      </aside>
    </div>
  </>
}

function MovePanel({move,bounds,destination,place,free}:{free:boolean; move:Movement; bounds:Bounds; destination?:Position; place:(value:string)=>void}){
  const {slot,align}=destination || move
  const activeValue = destination?.value || move.value
  const pxMatch = pixelCoords.exec(activeValue)
  const pctMatch = !pxMatch ? percentCoords.exec(activeValue) : null
  const count=move.peers.length
  const Previous=move.menu?ArrowLeft:ArrowUp
  const Next=move.menu?ArrowRight:ArrowDown
  function select(index:number,side:number){
    place(move.choices.find(c=>c.slot===index && c.align===side)?.value || '')
  }
  const pxX = pxMatch ? Number(pxMatch[1]) : 0
  const pxY = pxMatch ? Number(pxMatch[2]) : 0
  const minX = Math.min(bounds.minX, pxX)
  const maxX = Math.max(bounds.maxX, pxX, minX + 100)
  const minY = Math.min(bounds.minY, pxY)
  const maxY = Math.max(bounds.maxY, pxY, minY + 100)
  return <div className="move-panel">
    <h3>Расположение</h3>
    <div className="move-status" role="status">
      <small>Было · {move.value}</small>
      <strong>{destination ? destination.value : 'На исходном месте'}</strong>
    </div>
    {free && pxMatch && <div className="move-sliders">
      {([
        ['По горизонтали (px)', pxX, minX, maxX, (val:number)=>`Слева ${val}px, сверху ${pxY}px`],
        ['По вертикали (px)', pxY, minY, maxY, (val:number)=>`Слева ${pxX}px, сверху ${val}px`],
      ] as const).map(([label,val,min,max,format])=><label key={label}>
        <span className="move-slider-head"><span>{label}</span><strong>{val} px</strong></span>
        <input type="range" min={min} max={max} step="1" value={val} onChange={e=>place(format(Math.round(Number(e.target.value))))}/>
      </label>)}
    </div>}
    {free && pctMatch && <div className="move-sliders">
      {['По горизонтали','По вертикали'].map((label,i)=><label key={label}>{label}
        <input type="range" min="0" max="100" step="0.01" value={pctMatch[i+1]} onChange={e=>{
          const pair=pctMatch.slice(1)
          pair[i]=Number(e.target.value).toFixed(2)
          place('Слева '+pair[0]+'%, сверху '+pair[1]+'%')
        }}/>
      </label>)}
    </div>}
    {!free && !move.menu && <div className="pick-effects">
      {([[AlignLeft,'Слева'],[AlignCenter,'По центру'],[AlignRight,'Справа']] as const).map(([Icon,name],i)=>
        <button key={name} onClick={()=>select(slot,i)} aria-pressed={align===i}><Icon size={17}/>{name}</button>)}
    </div>}
    {!free && count>1 && <div className="pick-toggle">
      <button disabled={!slot} onClick={()=>select(slot-1,align)}><Previous size={16}/>{move.menu?'Левее':'Выше'}</button>
      <button disabled={slot===count-1} onClick={()=>select(slot+1,align)}><Next size={16}/>{move.menu?'Правее':'Ниже'}</button>
    </div>}
    <button className="move-reset" disabled={!destination} onClick={()=>place('')}><RotateCcw size={15}/>Вернуть на место</button>
    <p>{free?'Координаты задаются в пикселях относительно контейнера страницы и не разъезжаются в окнах предпросмотра.':move.menu?'Перетащите ссылку на место другого пункта меню.':count===1?'Перетащите элемент влево, в центр или вправо в пределах строки.':'Двигайте элемент вверх или вниз между строками, влево или вправо для выравнивания.'}</p>
    <p>Esc отменяет перетаскивание.</p>
  </div>
}
