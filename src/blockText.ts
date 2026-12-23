export function blockError(value:string) {
  const [title,...rows]=value.split('\n')
  if(/[<>]/.test(value) || [...value].some(c=>c!=='\n' && (c.charCodeAt(0)<32 || c.charCodeAt(0)===127)))return 'Введите обычный текст без HTML.'
  if(!title.trim() || title.length>80)return 'Нужен заголовок до 80 символов.'
  if(rows.length<1 || rows.length>8)return 'Добавьте от 1 до 8 строк под заголовком.'
  if(rows.some(row=>!row.replace(/^\* /,'').trim() || row.replace(/^\* /,'').length>180))
    return 'Заполните каждую строку, максимум 180 символов.'
  return ''
}
