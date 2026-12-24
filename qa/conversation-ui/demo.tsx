import {useRef,useState} from 'react'
import {ConversationPanel,type Conversation,type ConversationPanelProps,type Message,type MessagePage} from '../../src/features/conversation'
import './demo.css'

const projects = [{id:7,name:'Открытый город',first:12},{id:8,name:'Музей',first:20}]
const size = 25
const wait = (ms:number)=>new Promise(resolve=>setTimeout(resolve,ms))
const start = Date.now()-130*60_000
const stamp = (n:number)=>new Date(start+n*60_000).toISOString()

function record(id:number,seq:number,text:string,role:Message['role'],client_id:string):Message {
  return {id:id*10000+seq,conversation_id:id,seq,text,role,client_id,created_at:stamp(seq),kind:'chat',task_id:null}
}

const seeds:Conversation[] = [
  {id:12,project_id:7,title:'Расписание занятий',updated_at:stamp(126),last_seq:126},
  {id:13,project_id:7,title:'Контакты центра',updated_at:stamp(2),last_seq:2},
  {id:14,project_id:7,title:'Зимние мастер-классы',updated_at:stamp(1),last_seq:0},
  {id:20,project_id:8,title:'Программа экскурсий',updated_at:stamp(3),last_seq:1},
]
const history = seeds.flatMap(c=>Array.from({length:c.last_seq},(_,index)=>{
  const seq = index+1
  const row = record(c.id,seq,'Занятие №'+seq+' · Обсуждение расписания на неделю.',
    seq%2?'user':'assistant','demo-'+c.id+'-'+seq)
  if (c.id===20) row.text='Когда открывается выставка музея?'
  if (c.id===13) row.text=seq===1?'Где показать контакты центра?':'Можно добавить часы работы в раздел «Контакты».'
  if (c.id===12) {
    if (seq===121) row.text='Хочу сделать расписание понятнее.'
    if (seq===122) row.text='Какие сведения важнее всего для посетителей?'
    if (seq===123) row.text='День недели, время начала и стоимость.\n\nЕщё нужна отметка для бесплатных занятий.'
    if (seq===124) return {...row,kind:'task_link' as const,task_id:42,text:'Фильтр бесплатных занятий уже обсуждали в отдельной задаче.'}
    if (seq===125) row.text='Давайте добавим таблицу с расписанием на неделю.'
    if (seq===126) return {...row,kind:'clarification' as const,task_id:null,text:'На какой странице разместить таблицу?'}
  }
  return row
}))

export function Demo() {
  const [project,setProject] = useState(projects[0])
  const [active,setActive] = useState<number|null>(project.first)
  const [conversations,setConversations] = useState(seeds)
  const [messages,setMessages] = useState<Message[]>(history)
  const [oldest,setOldest] = useState<Record<number,number>>({})
  const [loading,setLoading] = useState(false)
  const [fail,setFail] = useState(false)
  const [slow,setSlow] = useState(false)
  const [task,setTask] = useState<number|null>(null)
  const [calls,setCalls] = useState<string[]>([])
  const revision = useRef(0)
  const nextId = useRef(30)
  const sequences = useRef(new Map(seeds.map(c=>[c.id,c.last_seq])))
  function nextRow(id:number,text:string,role:Message['role'],clientId:string) {
    const seq = (sequences.current.get(id) ?? 0)+1
    sequences.current.set(id,seq)
    return {...record(id,seq,text,role,clientId),created_at:new Date().toISOString()}
  }
  const records = messages.filter(m=>m.conversation_id===active)
  const first = active===null ? 1 : oldest[active] ?? Math.max(1,records.length-size+1)
  const page:MessagePage = {items:records.filter(m=>m.seq>=first),has_more:first>1,next_before_seq:first>1?first:null}

  // Fault injection for the browser test only: an overlapping page and a stale row.
  if (location.search==='?stress' && page.items.length) {
    page.items.unshift(page.items[0],history.find(row=>row.conversation_id!==active)!)
  }

  function select(id:number|null) {
    revision.current++
    setTask(null)
    setActive(id)
    setLoading(false)
  }

  async function older(before:number) {
    if (!active || loading) return
    const version = revision.current
    setLoading(true)
    await wait(350)
    if (version!==revision.current) return
    // A real handler merges the older page with the current one, keyed by seq.
    const earlier = records.filter(m=>m.seq<before).slice(-size)
    const merged = new Map([...earlier,...page.items].filter(m=>m.conversation_id===active).map(m=>[m.seq,m]))
    setOldest(prev=>({...prev,[active]:Math.min(...merged.keys())}))
    setLoading(false)
  }

  function append(item:Message) {
    setMessages(prev=>[...prev,item])
    setConversations(prev=>prev.map(c=>c.id===item.conversation_id
      ? {...c,last_seq:item.seq,updated_at:item.created_at} : c))
    setOldest(prev=>({...prev,[item.conversation_id]:prev[item.conversation_id] ?? first}))
  }

  const send:ConversationPanelProps['onSend'] = async ({text,client_id})=>{
    const version = revision.current
    setCalls(prev=>[...prev,client_id])
    await wait(slow?1800:140)
    if (fail) throw Error('Тестовый сбой')
    const id = active ?? nextId.current++
    const row = nextRow(id,text,'user',client_id)
    if (active===null) {
      setConversations(prev=>[...prev,{id,project_id:project.id,title:text.trim().slice(0,60),
        last_seq:0,updated_at:row.created_at}])
      if (version===revision.current) select(id)
    }
    append(row)
  }

  const props:ConversationPanelProps = {
    projectId:project.id,projectName:project.name,conversations,activeId:active,page,
    busy:loading,error:null,onNew:()=>select(null),onSelect:select,onLoadOlder:older,
    onOpenTask:setTask,onSend:send,
    actionSlot:task!==null ? <span>Связана задача №{task}</span> : null
  }
  return <>
    <div className="demo-controls">
      <strong>Демо · Тестовые данные</strong>
      <select aria-label="Сайт" value={project.id} onChange={event=>{
        const site = projects.find(p=>p.id===Number(event.target.value))!
        setProject(site)
        select(site.first)
      }}>
        {projects.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}
      </select>
      <label><input type="checkbox" checked={fail} onChange={e=>setFail(e.target.checked)}/>Сбой отправки</label>
      <label><input type="checkbox" checked={slow} onChange={e=>setSlow(e.target.checked)}/>Задержка</label>
      <button disabled={!active || loading} onClick={()=>{
        if (active) append(nextRow(active,'Новая реплика для проверки прокрутки.','assistant',crypto.randomUUID()))
      }}>Новая реплика</button>
      <output data-calls={JSON.stringify(calls)}>{task?'Задача №'+task:'Отправок · '+calls.length}</output>
    </div>
    <ConversationPanel {...props}/>
  </>
}
