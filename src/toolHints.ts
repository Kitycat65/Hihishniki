import type {Layout} from './api'
import {layouts} from './blockText'

export type Choice='content'|'move'|'image'|'style'|Layout|'ask'
export const toolNames:Record<Choice,string>={content:'Текст страницы',move:'Перемещение',image:'Картинка',
  style:'Оформление',ask:'Уточнить запрос',...layouts,note:'Новый блок'}
export type Page={title:string;name:string;targets:{label:string;selector:string;content?:string;canInsert?:boolean;move?:unknown}[]}

export function locate(pages:Page[], text:string, tool:Choice){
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
