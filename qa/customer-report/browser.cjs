// NODE_PATH and test environment as in qa/windows/README.md. Run from the repo root.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const {execFileSync} = require('node:child_process')

require('../windows/harness.cjs')(async ({page,click,python,temp,frame,transfer,local})=>{
  assert.equal(local,false)
  page.setDefaultTimeout(15000)
  const work = page.locator('.cr-work')
  const view = page.frameLocator('iframe[title="Отчёт для заказчика"]')
  const shots = process.env.REPORT_SHOTS
  const destination = shots || temp
  const snap = async name=>{
    if (shots) await page.screenshot({path:path.join(shots,name+'.png'),animations:'disabled'})
  }
  async function request(url,post=false,body) {
    return page.evaluate(async ({url,post,body})=>{
      const response = await fetch('/api/'+url,{method:post?'POST':'GET',
        headers:{'X-MVP':sessionStorage.getItem('mvp'),'Content-Type':'application/json'},
        body:JSON.stringify(body)})
      if (!response.ok) throw Error('Fixture HTTP '+response.status)
      return response.json()
    },{url,post,body})
  }
  async function save(button,extension) {
    const [download] = await Promise.all([page.waitForEvent('download'),click(button)])
    assert.equal(download.suggestedFilename(),'Отчёт по правкам.'+extension)
    return fs.readFileSync(await download.path(),'utf8')
  }
  async function preview() {
    await click('Предпросмотр отчёта')
    await view.locator('article').first().waitFor()
  }
  async function layout(width) {
    await page.setViewportSize({width,height:844})
    await work.evaluate(el=>el.closest('dialog').getAnimations().forEach(a=>a.finish()))
    for (const selector of ['dialog:has(.cr-work) .cr-work','.cr-work .cr-scroll','.cr-work .cr-setup']) {
      const area = page.locator(selector)
      if (await area.isVisible()) assert.ok(await area.evaluate(el=>el.scrollWidth<=el.clientWidth+1),selector)
    }
    if (await work.locator('iframe').count()) {
      assert.ok(await view.locator('body').evaluate(el=>el.scrollWidth<=el.clientWidth+1))
    }
  }
  async function accept() {
    await click('Подтвердить карточку')
    await click('Выполнить тест')
    await page.locator('dialog .result-files').waitFor()
    await click('Принять правку №1')
    await page.locator('dialog').waitFor({state:'detached'})
    await page.frameLocator('iframe[title="Рабочая версия"]').locator('body').waitFor()
  }
  const close = async()=>{
    await page.keyboard.press('Escape')
    await work.waitFor({state:'detached'})
    await click('Закрыть окно')
    await page.locator('dialog').waitFor({state:'detached'})
  }
  const site = (await request('home')).active_project_id
  const base = 'projects/'+site
  await click('Обзор сайта')
  await click('Подготовить отчёт')
  await work.getByText('Принятых правок пока нет.').waitFor()
  await close()
  for (const name of ['T1','T6','T4']) {
    if (name!=='T1') await click('Новая задача')
    await click(name)
    await click('Создать карточку')
    await accept()
  }
  const report = await request(base+'/report')
  assert.equal(report.items.length,3)
  const [first,second,last] = report.items
  const snapshot = ()=>Promise.all([request(base+'/report'),request(base+'/stats'),request(base+'/journal'),
    ...report.items.map(item=>request('tasks/'+item.id))])
  const initial = await snapshot()
  const route = '**/api/projects/'+site+'/report'
  await page.route(route,r=>r.abort(),{times:1})
  await click('Обзор сайта')
  await click('Повторить загрузку')
  await page.locator('.customer-report summary').click()
  assert.ok((await save('Скачать отчёт (.txt)','txt')).includes(first.request))
  await click('Подготовить отчёт')
  await layout(1380)
  await snap('selection')
  const search = work.getByLabel('Поиск задач')
  const filter = work.getByLabel('Фильтр по странице')
  const count = n=>work.getByText('Выбрано '+n+' из 3',{exact:true}).waitFor()
  await count(3)
  await click('Снять выбор')
  assert.ok(await work.getByText('Предпросмотр отчёта').isDisabled())
  await search.fill('неттакойзадачи')
  await work.getByText(/Ничего не найдено/).waitFor()
  await click('Сбросить фильтры')
  await filter.selectOption({label:second.page})
  assert.equal(await work.locator('.cr-task').count(),1)
  await click('Только найденные · 1')
  await count(1)
  await filter.selectOption('')
  await search.fill('№'+first.id)
  await count(1)
  await click('Только найденные · 1')
  await search.fill(first.title)
  await count(1)
  await search.fill('')
  await work.locator('.cr-task summary').first().click()
  const changes = work.locator('.cr-task details[open]')
  const field = label=>changes.getByLabel(label,{exact:true})
  const original = await field('Что изменилось').inputValue()
  await field('Что изменилось').fill('Отменяемая правка')
  await click('Восстановить исходный текст')
  assert.equal(await field('Что изменилось').inputValue(),original)
  const title = 'Сводка «Лето» & "осень" < >'
  const htmlText = '<script>window.injected=true</script><img src="bad" onerror="alert(1)">'
  await work.getByLabel('Заголовок отчёта').fill(title)
  await work.getByLabel('Вступление').fill('Для проверки вёрстки & переноса строк')
  await field('Что изменилось').fill(htmlText)
  const long = 'Занятие'.repeat(43)+'\n'+Array.from({length:65},(_,i)=>
    'Строка '+(i+1)+' · Основы программирования для начинающих').join('\n')
  await field('Стало').fill(long)
  await layout(375)
  await snap('mobile')
  await work.getByLabel('Заголовок отчёта').focus()
  await page.keyboard.press('Tab')
  assert.ok(await work.getByLabel('Вступление').evaluate(el=>el.matches(':focus-visible') && getComputedStyle(el).outlineStyle!=='none'))
  await preview()
  await layout(375)
  await snap('mobile-preview')
  await layout(1380)
  await snap('preview')
  assert.equal(await view.locator('h1').innerText(),title)
  assert.equal(await view.locator('article').count(),1)
  assert.equal(await view.locator('script,img').count(),0)
  await page.route(route,r=>r.abort(),{times:1})
  await click('Скачать TXT')
  await click('Повторить сверку')
  await work.getByText('Список актуален.').waitFor()
  const txt = await save('Скачать TXT','txt')
  const html = await save('Скачать HTML','html')
  for (const content of [txt,html]) {
    assert.ok(content.startsWith('\uFEFF'))
    assert.ok(content.includes(long))
    assert.ok(!content.includes(first.request))
    assert.ok(!content.includes(second.title))
    assert.ok(!content.includes('/view/'))
    assert.ok(content.includes('Задач в отчёте — 1'))
  }
  assert.ok(txt.includes(htmlText))
  assert.ok(!html.includes('<script>'))
  assert.ok(html.includes('&lt;script&gt;'))
  const offline = await page.context().browser().newPage()
  const external = []
  await offline.route('**/*',r=>{external.push(r.request().resourceType());return r.abort()})
  await offline.setContent(html)
  assert.equal(await offline.locator('main').innerText(),await view.locator('main').innerText())
  assert.deepEqual(external,[])
  const pdf = await offline.pdf({path:path.join(destination,'print.pdf'),preferCSSPageSize:true})
  assert.ok((pdf.toString('latin1').match(/\/Type\s*\/Page\b/g)||[]).length>=2)
  await offline.close()
  // Verify that the button targets the isolated report. Do not open the operator's print dialog.
  await work.locator('iframe').evaluate(el=>{el.contentWindow.print=()=>el.dataset.printed='yes'})
  await click('Печать / PDF')
  await work.locator('iframe[data-printed="yes"]').waitFor()
  assert.deepEqual(await snapshot(),initial)
  console.log('OK legacy TXT, selection, editing, search, focus, errors, 375/1380 px, TXT/HTML, A4, unchanged task and journal')

  await click('К выбору')
  await click('Выбрать все')
  await preview()
  const downloads = []
  page.on('download',download=>downloads.push(download))
  const task = 'tasks/'+last.id
  const undo = await request(task+'/undo',true)
  await request(task+'/restore',true,{stage_id:undo.stage_id})
  await click('Скачать HTML')
  await work.getByText(/Экспорт остановлен.*Больше не приняты/).waitFor()
  await work.getByText('Выбрано 2 из 2').waitFor()
  assert.equal(downloads.length,0)
  assert.equal(await field('Что изменилось').inputValue(),htmlText)
  const restore = await request(task+'/rollback/undo/preview',true)
  await request(task+'/rollback/undo/confirm',true,{stage_id:restore.stage_id})
  await click('Обновить список')
  await count(2)
  await work.getByText(/Стали доступны/).waitFor()
  assert.ok(!await work.locator('.cr-task').filter({hasText:last.title}).getByRole('checkbox').isChecked())
  await preview()
  // Server-side field change simulated on just one GET, without mutating accepted data.
  await page.route(route,async r=>{
    const response = await r.fetch()
    const json = await response.json()
    json.items[1].result = 'Новая формулировка'
    await r.fulfill({response,json})
  },{times:1})
  await click('Скачать TXT')
  await work.getByText(/Экспорт остановлен.*Данные изменились/).waitFor()
  await count(1)
  assert.equal(downloads.length,0)
  assert.equal(await field('Что изменилось').inputValue(),htmlText)
  await click('Обновить список')
  await work.getByText(/Данные изменились/).waitFor()
  await work.getByLabel('Включить обращения заказчика').check()
  await preview()
  assert.ok((await save('Скачать TXT','txt')).includes(first.request))
  await close()
  console.log('OK real rollback and restore, simulated field change, blocked exports, preserved edits and opt-in')

  const fixture = path.join(temp,'Парк.zip')
  execFileSync(python,['-c',`import sys,zipfile
with zipfile.ZipFile(sys.argv[1],"w") as z:
 z.writestr("index.html",'<html><head><meta charset="UTF-8"></head><body><h1>Парк</h1></body></html>')`,fixture])
  await page.locator('input[accept=".zip"]').setInputFiles(fixture)
  await page.locator('.sidebar-logo p').filter({hasText:'Парк'}).waitFor()
  await click('Свободный')
  const privateMessage = 'Хочу, чтобы всё было классно'
  await page.getByLabel('Исходное сообщение').fill(privateMessage)
  await click('Создать карточку')
  await click('Открыть карточку')
  for (const [i,text] of ['Главная','Заголовок','Новый заголовок'].entries())
    await page.locator('.questions input').nth(i).fill(text)
  await click('Учесть ответы в карточке')
  await page.getByText(/Ответы учтены/).waitFor()
  await page.locator('.pick-launch').click()
  await click('Текст страницы')
  await frame.locator('h1[data-pick]').click()
  await page.getByLabel('Новый текст').fill('Городской парк')
  await frame.getByText('Городской парк',{exact:true}).waitFor()
  await page.locator('.pick-agree input').check()
  await transfer()
  await accept()
  await click('Обзор сайта')
  await click('Подготовить отчёт')
  await work.getByText('Выбрано 1 из 1').waitFor()
  assert.ok(!await work.getByLabel('Включить обращения заказчика').isChecked())
  assert.notEqual(await work.getByLabel('Заголовок отчёта').inputValue(),title)
  await preview()
  for (const content of [await save('Скачать TXT','txt'),await save('Скачать HTML','html')]) {
    assert.ok(content.includes('Городской парк'))
    assert.ok(!content.includes(privateMessage))
    assert.ok(!content.includes('Строка 65'))
    assert.ok(!content.includes(first.request))
  }
  console.log('OK ZIP project, actual TXT/HTML content, no draft or selection leakage')
})
