import type {Layout} from './api'

export const layouts:Record<Layout,string>={
  note:'Текст',list:'Список',table:'Таблица',cards:'Карточки',faq:'Вопросы и ответы'
}
export function blockError(value:string,layout:Layout) {
  const [title,...rows]=value.split('\n')
  if(/[<>]/.test(value) || [...value].some(c=>c!=='\n' && (c.charCodeAt(0)<32 || c.charCodeAt(0)===127)))return 'Введите обычный текст без HTML.'
  if(!title.trim() || title.length>80)return 'Нужен заголовок до 80 символов.'
  if(rows.length<1 || rows.length>8)return 'Добавьте от 1 до 8 строк под заголовком.'
  if(rows.some(row=>!row.replace(/^\* /,'').trim() || row.replace(/^\* /,'').length>180))
    return 'Заполните каждую строку, максимум 180 символов.'
  if(layout!=='list' && layout!=='note' && rows.some(row=>{
    const pair=row.replace(/^\* /,'').split('|')
    return pair.length!==2 || pair.some(part=>!part.trim())
  }))return 'В каждой строке нужны две части через |.'
  return ''
}
