import {Component, createRef, memo, useEffect, useState} from 'react'
import {ArrowDown, ArrowUpRight, Bot, Check, Copy, MessageCircleQuestion, MessagesSquare, UserRound} from 'lucide-react'
import type {ConversationPanelProps,Message} from './types'

type Props = Pick<ConversationPanelProps,'onOpenTask'|'onLoadOlder'|'busy'|'actionSlot'> & {
  items:Message[]; before:number|null; unavailable:boolean
}
const stamp = new Intl.DateTimeFormat('ru-RU',{day:'numeric', month:'short',hour:'2-digit',minute:'2-digit'})

const Bubble = memo(function Bubble({item,onOpenTask}:{item:Message;onOpenTask:Props['onOpenTask']}) {
  const [feedback,setFeedback] = useState('')
  useEffect(()=>{
    if (!feedback) return
    const id = setTimeout(()=>setFeedback(''),2400)
    return ()=>clearTimeout(id)
  },[feedback])
  async function copy() {
    try {
      await navigator.clipboard.writeText(item.text)
      setFeedback('Скопировано')
    } catch {
      setFeedback('Не удалось скопировать')
    }
  }
  const mine = item.role==='user'
  const question = item.kind==='clarification'
  const Icon = question ? MessageCircleQuestion : mine ? UserRound : Bot
  return <article data-seq={item.seq} className={'cv-bubble '+(mine?'cv-mine':'')+(question?' cv-question':'')}>
    <div className="cv-meta">
      <Icon/><strong>{mine?'Вы':'Агент'}{question?' · Уточнение':''}</strong>
      <time dateTime={item.created_at}>{stamp.format(new Date(item.created_at))}</time>
      <button type="button" aria-label="Скопировать сообщение" title="Скопировать сообщение" onClick={copy}>
        {feedback==='Скопировано'?<Check/>:<Copy/>}
      </button>
    </div>
    <p>{item.text}</p>
    {item.kind==='task_link' && Number.isSafeInteger(item.task_id) && item.task_id>0 &&
      <button type="button" className="cv-task" onClick={()=>onOpenTask(item.task_id)}>
        Открыть задачу №{item.task_id}<ArrowUpRight/>
      </button>}
    <span role="status">{feedback}</span>
  </article>
})

type Snapshot = {anchor?:HTMLElement; top:number; pinned:boolean}

// Read the position before React inserts older messages. The same row can then
// stay in view even if an incoming message was appended in the same update.
export class Thread extends Component<Props,{unread:boolean},Snapshot> {
  state = {unread:false}
  private feed = createRef<HTMLDivElement>()
  private pinned = true
  private observer?:ResizeObserver

  componentDidMount() {
    const feed = this.feed.current!
    this.bottom()
    this.observer = new ResizeObserver(()=>{
      if (this.pinned && feed.clientHeight) feed.scrollTop=feed.scrollHeight
    })
    this.observer.observe(feed)
  }

  componentWillUnmount() {
    this.observer?.disconnect()
  }

  getSnapshotBeforeUpdate(previous:Props):Snapshot {
    const feed = this.feed.current!
    const oldest = previous.items[0]?.seq
    const anchor = oldest && oldest!==this.props.items[0]?.seq
      ? feed.querySelector<HTMLElement>('[data-seq="'+oldest+'"]') ?? undefined : undefined
    return {anchor,top:anchor?.offsetTop ?? 0,pinned:this.pinned}
  }

  componentDidUpdate(previous:Props,_state:unknown,snapshot:Snapshot) {
    const feed = this.feed.current!
    const {anchor,top,pinned} = snapshot
    const appended = (this.props.items.at(-1)?.seq ?? 0) > (previous.items.at(-1)?.seq ?? 0)
    if (anchor?.isConnected) {
      feed.scrollTop+=anchor.offsetTop-top
      this.pinned = this.atBottom()
    } else if (pinned && feed.clientHeight) {
      this.bottom()
    }
    if (!this.pinned && appended && !this.state.unread) this.setState({unread:true})
  }

  private atBottom() {
    const el = this.feed.current!
    return el.scrollHeight-el.scrollTop-el.clientHeight<24
  }

  private bottom = ()=>{
    const el = this.feed.current!
    el.scrollTop=el.scrollHeight
    this.pinned=true
    if (this.state.unread) this.setState({unread:false})
  }

  render() {
    const {items,before,busy,onLoadOlder,onOpenTask,actionSlot,unavailable} = this.props
    return <div className="cv-thread">
      <div className="cv-feed" ref={this.feed} role="log" tabIndex={0} aria-label="Сообщения" onScroll={()=>{
        if (!this.feed.current?.clientHeight) return
        this.pinned=this.atBottom()
        if (this.pinned && this.state.unread) this.setState({unread:false})
      }}>
        <div className="cv-stream">
          {before!==null && <button type="button" className="cv-older" disabled={busy}
            onClick={()=>onLoadOlder(before)}>Загрузить предыдущие</button>}
          {!items.length && <div className="cv-empty"><MessagesSquare/>
            <strong>{busy?'Загружаем переписку…':unavailable?'Выберите разговор этого сайта':'Начните разговор'}</strong>
            {!busy && !unavailable && <span>Задайте вопрос или опишите, что хотите изменить на сайте.</span>}
          </div>}
          {items.map(item=><Bubble key={item.seq} item={item} onOpenTask={onOpenTask}/>)}
          {actionSlot}
        </div>
      </div>
      {this.state.unread && <button type="button" className="cv-new" onClick={this.bottom}>
        <ArrowDown/>К новым сообщениям
      </button>}
    </div>
  }
}
