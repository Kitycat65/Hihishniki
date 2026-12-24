import type {CustomerDocument,Report} from './model'

export function originalText(report:Report) {
  return ['Отчёт по принятым правкам · '+report.site,
    ...report.items.map(t=>[
      '№'+t.id+' · '+t.title+' · '+t.page,
      'Просьба заказчика','«'+t.request+'»',
      'Что сделали',t.change,
      ...(t.before && t.after?[t.before+' → '+t.after]:[]),
      'Ожидаемый результат',t.result,
      'Как проверить',...t.checks.map(c=>'• '+c),
    ].join('\n'))].join('\n\n')
}

function heading(item:CustomerDocument['items'][number]) {
  return '№'+item.id+' · '+item.title+' · '+item.page
}

function facts(doc:CustomerDocument) {
  return doc.site+' · '+doc.date+' · Задач в отчёте — '+doc.items.length
}

export function asText(doc:CustomerDocument) {
  return [doc.title,facts(doc),doc.intro,'По страницам\n'+doc.summary,
    ...doc.items.map(item=>[heading(item),...item.fields.map(pair=>pair.join('\n'))].join('\n\n'))
  ].filter(Boolean).join('\n\n')
}

function escape(value:string) {
  return value.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
    .replaceAll('"','&quot;').replaceAll("'",'&#39;')
}

const styles = `
  @page { size:A4; margin:17mm 18mm 19mm }
  * { box-sizing:border-box }
  body { margin:0; color:#272421; background:white; font:15px/1.5 Arial,sans-serif; overflow-wrap:anywhere }
  main { max-width:790px; margin:auto; padding:clamp(16px,5vw,46px) }
  header { border-top:4px solid #bd5214; padding-top:16px }
  h1,h2,h3,p { white-space:pre-wrap; margin:0; orphans:3; widows:3 }
  h1,h2,h3 { break-after:avoid; line-height:1.26 }
  h1 { font-size:1.8em; letter-spacing:-.02em }
  h2 { font-size:1.25em; margin-bottom:13px }
  h3 { font-size:.94em; color:#8d3c10; margin:12px 0 3px }
  header p { margin-top:10px }
  .facts { color:#62564d }
  section { border-left:3px solid #db935a; padding-left:15px; margin:22px 0 }
  section h2 { font-size:1em; margin-bottom:3px }
  article { border-top:1px solid #ccbeb3; padding-top:18px; margin-top:22px }
  @media print {
    main { padding:0; max-width:none }
    body { font-size:10.5pt; line-height:1.38 }
    article { padding-top:4mm; margin-top:6mm }
    section { break-inside:avoid }
  }`

export function asHtml(doc:CustomerDocument) {
  return `<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${escape(doc.title)}</title><style>${styles}</style></head>
<body><main><header><h1>${escape(doc.title)}</h1><p class="facts">${escape(facts(doc))}</p>
${doc.intro ? '<p>'+escape(doc.intro)+'</p>' : ''}</header>
<section><h2>По страницам</h2><p>${escape(doc.summary)}</p></section>
${doc.items.map(item=>`<article><h2>${escape(heading(item))}</h2>
${item.fields.map(([label,value])=>`<div><h3>${escape(label)}</h3><p>${escape(value)}</p></div>`).join('\n')}
</article>`).join('\n')}
</main></body></html>`
}

export function download(text:string,extension:'txt'|'html') {
  const link = document.createElement('a')
  const type = extension==='txt'?'text/plain':'text/html'
  link.href = URL.createObjectURL(new Blob(['\uFEFF',text],{type:type+';charset=utf-8'}))
  link.download = 'Отчёт по правкам.'+extension
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}
