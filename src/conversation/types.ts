import type {ReactNode} from 'react'

export type Conversation = {
  id:number
  project_id:number
  title:string
  updated_at:string
  last_seq:number
}

export type Message = {
  id:number
  conversation_id:number
  seq:number
  role:'user'|'assistant'
  text:string
  created_at:string
  client_id:string
} & ({kind:'chat'|'clarification'; task_id:null} | {kind:'task_link'; task_id:number})

export type MessagePage = {
  items:Message[]
  has_more:boolean
  next_before_seq:number|null
}

export type ConversationPanelProps = {
  projectId:number
  projectName:string
  conversations:Conversation[]
  activeId:number|null
  page:MessagePage
  busy:boolean
  error:string|null
  onNew:()=>void
  onSelect:(id:number)=>void
  onLoadOlder:(beforeSeq:number)=>void
  onOpenTask:(taskId:number)=>void
  onSend:(input:{text:string; client_id:string})=>Promise<void>
  actionSlot?:ReactNode
  dictationSlot?:ReactNode
}
