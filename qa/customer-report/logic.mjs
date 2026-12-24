// Node 24, from the repository root: node --test qa/customer-report/logic.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import {start,search,documentData,reconcile} from '../../src/features/projects/customer-report/model.ts'
import {asHtml,asText,originalText} from '../../src/features/projects/customer-report/export.ts'

const raw = 'Точное обращение, не для передачи'
const sample = {id:12,page:'Каталог',title:'Текст кнопки',request:raw,change:'Смена подписи',before:'Было',
  after:'Строка 1\nСтрока 2',result:'Отображение новой подписи',checks:['Открыть каталог','Сравнить'],
  token:'private-token',comment:'private-note',file:'<html>private-code</html>',preview_url:'/view/private-path'}
const report = {site:'Учебный проект',items:[sample,{...sample,id:24,title:'Время работы',page:'Контакты'}]}
const draft = {...start(report),selected:[12],edits:{12:{...sample,title:'«Москва» < > & " <script>1</script>'}}}

test('Поиск и сводка относятся к выбранным задачам',()=>{
  for (const q of ['№ 12','текСТ','КАТАЛОГ']) assert.deepEqual(search(report.items,q,''),[sample])
  assert.deepEqual(search(report.items,'12','Контакты'),[])
  const doc = documentData(report,draft,'01.03.2027')
  assert.equal(doc.summary,'Каталог — 1')
  assert.equal(doc.items.length,1)
  assert.ok(!asText(doc).includes('Контакты'))
  assert.equal(documentData(report,{...draft,selected:[]},'').items.length,0)
})

test('Одинаковые данные в TXT и HTML, обращения только по выбору',()=>{
  const doc = documentData(report,draft,'01.03.2027')
  const html = asHtml(doc)
  assert.match(html,/&lt;script&gt;1&lt;\/script&gt;/)
  assert.doesNotMatch(html,/<script|<link|<img|https?:/i)
  for (const text of [html,asText(doc)]) {
    assert.ok(!text.includes(raw))
    assert.ok(!text.includes('private-'))
    assert.ok(text.includes('Строка 1\nСтрока 2'))
    assert.ok(text.includes('Ожидаемый результат'))
    assert.ok(text.includes('Как проверить'))
  }
  assert.ok(asText(documentData(report,{...draft,requests:true},'')).includes(raw))
  assert.ok(originalText(report).includes(raw))
  assert.equal(report.items[0].title,'Текст кнопки')
})

test('Изменение данных и откат снимают выбор, возврат и новые задачи требуют явного выбора',()=>{
  const newer = {site:report.site,items:[sample,{...sample,id:30}]}
  const updated = reconcile(report,newer,draft)
  assert.match(updated.notice,/№24.*№30/)
  assert.deepEqual(updated.draft.selected,[12])
  assert.deepEqual(updated.draft.edits,draft.edits)
  for (const key of ['request','page','title','before','after','change','result','checks']) {
    const row = {...sample,[key]:key==='checks'?['Проверить заново']:'Новое значение'}
    const diff = reconcile(report,{...report,items:[row,report.items[1]]},draft)
    assert.match(diff.notice,/изменились.*№12/)
    assert.deepEqual(diff.draft.selected,[])
    assert.deepEqual(diff.draft.edits,{})
  }
  const empty = {...report,items:[]}
  const removed = reconcile(report,empty,draft)
  assert.deepEqual(reconcile(empty,report,removed.draft).draft.selected,[])
  assert.equal(reconcile(report,report,draft).notice,'')
})

test('Дубли обращения, служебные ссылки и полные HTML-файлы не попадают в подготовленный отчёт',()=>{
  const item = {...sample,title:raw,change:'Правка · '+raw,after:'<!DOCTYPE html><html>Личный файл</html>',
    result:'Открыть /view/temporary/preview/live/site/index.html'}
  const source = {site:'Проверка',items:[item]}
  const doc = documentData(source,{...start(source),intro:'http://localhost:8787/#private'},'')
  for (const output of [asHtml(doc),asText(doc)]) {
    assert.ok(!output.includes(raw))
    assert.doesNotMatch(output,/temporary|private|Личный файл/)
  }
})
