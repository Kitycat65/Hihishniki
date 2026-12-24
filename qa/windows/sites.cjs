// Each run uses a single-use home and synthetic ZIPs with different layouts.
const {execFileSync}=require('node:child_process')
const path=require('node:path')
const assert=require('node:assert/strict')

const sites=[
  ['Музей','Экскурсии','Таблица','table','Часы работы\nСреда | 10–18\n* Суббота | 10–20','tr','таблицу расписания'],
  ['Клиника','Приём пациентов','Вопросы и ответы','faq','Вопросы\nГде вход? | Во дворе\nЧто взять? | Паспорт','details','раздел FAQ'],
  ['Прокат','Летний сезон','Карточки','cards','Программы\nПо воде | Каяки\nПо лесу | Велосипеды','article','сетку карточек услуг'],
  ['Театр','Билеты','Список','list','Правила\nПриходите заранее\n* Сохраняйте билет','li','список правил'],
]
require('./harness.cjs')(async({python,temp,page,frame,transfer,click,local})=>{
  const before=page.frameLocator('iframe[title="Сайт до изменений"]')
  const after=page.frameLocator('iframe[title="Сайт после изменений"]')
  const working=page.frameLocator('iframe[title="Рабочая версия"]')
  for(const [name,title,format,layout,copy,element,intent] of sites){
    const fixture=path.join(temp,name+'.zip')
    if(name==='Музей')execFileSync(python,['-B','qa/windows/demo.py',fixture])
    else execFileSync(python,['-c',`import sys,zipfile
with zipfile.ZipFile(sys.argv[1],"w") as z:
 z.writestr("index.html","<html><body><h1>Главная</h1><a href='архив/лето.html'>Подробнее</a></body></html>")
 z.writestr("архив/лето.html",'<html><head><meta charset="utf-8"></head><body style="font:18px system-ui;color:#254030"><main><h1>'+sys.argv[2]+'</h1><p>Вход свободный</p></main></body></html>')`,fixture,title])
    await page.locator('input[accept=".zip"]').setInputFiles(fixture)
    await page.locator('.sidebar-logo p').filter({hasText:name}).waitFor()
    await click('Свободный')
    await page.getByLabel('Исходное сообщение').fill('Добавьте '+intent+' под заголовком «'+title+'».')
    await click('Создать карточку')
    const auto=process.argv.includes('--auto')
    const rows='h1 + section '+element
    if(auto){
      const input=page.getByLabel('Ответ агенту')
      const expected=copy.split('\n').slice(1).map(s=>s.replace(/^\* /,''))
      await input.fill(expected.map(s=>s.replace(' | ',layout==='cards'?' — ':' ')).join('; '),{timeout:180000})
      await click('Отправить ответ')
      const summary=page.locator('.free-summary')
      await summary.waitFor({timeout:local?180000:8500})
      assert.equal(await page.locator('.task-panel,dialog').count(),0)
      for(const row of expected)assert.ok((await summary.innerText()).includes(row))
      assert.ok((await summary.innerText()).includes('архив/лето.html'))
      if(local)assert.equal(await page.getByText(/Qwen не ответила/).count(),0)
      if(layout==='table')await page.reload()
    }else{
      if(process.argv.includes('--chat')){
        const button=page.getByRole('button',{name:'Открыть редактор · '+format,exact:true})
        await button.click({timeout:180000})
        assert.equal(await page.locator('.task-panel').count(),0)
      } else {
        await page.getByRole('button',{name:'Открыть карточку',exact:true}).click({timeout:180000})
        const questions=page.locator('.questions input')
        await questions.first().waitFor()
        for(let i=0;i<await questions.count();i++)await questions.nth(i).fill(i?copy.split('\n').slice(1).map(s=>s.replace(/^\* /,'').replace(' | ',layout==='cards'?' — ':' ')).join('; '):title)
        await click('Учесть ответы в карточке')
        await page.getByText(/Ответы учтены/).waitFor()
        await page.locator('.pick-launch').click()
        if(local)await click('Подобрать с Qwen')
        const rec=page.locator('.tool-choice button').filter({hasText:local?'Qwen предлагает':'По заявке'})
        await rec.waitFor({timeout:180000})
        assert.ok((await rec.innerText()).includes(format),await rec.innerText())
        await rec.click()
      }
      await page.getByLabel('Текст блока').waitFor()
      assert.equal(await page.getByLabel('Страница сайта').inputValue(),'архив/лето.html')
      assert.equal(await page.getByLabel('Формат блока').inputValue(),layout)
      if(local && layout!=='list'){
        await click('Предложить текст с Qwen')
        const proposal=page.locator('.block-editor [role="status"]')
        await proposal.waitFor({timeout:180000})
        console.log(await proposal.innerText())
        await click('Подставить текст')
        const rows=(await page.getByLabel('Текст блока').inputValue()).split('\n').slice(1)
        assert.deepEqual(rows,copy.split('\n').slice(1).map(s=>s.replace(/^\* /,'')))
      }else await page.getByLabel('Текст блока').fill(copy)
      await frame.locator(rows).nth(1).waitFor({state:'attached'})
      if(await page.locator('.pick-agree input').count())await page.locator('.pick-agree input').check()
      await transfer()
      await click('Подтвердить карточку')
    }
    const [run]=await Promise.all([
      page.waitForResponse(r=>r.request().method()==='POST' && r.url().endsWith('/run'),{timeout:180000}),
      click(auto?'Подтвердить и показать результат':local?'Передать агенту':'Выполнить тест')
    ])
    const result=await run.json()
    assert.equal(result.status,'review',result.attempts?.at(-1)?.summary || 'Run HTTP '+run.status())
    await after.locator(rows).nth(1).waitFor({timeout:180000})
    if(local && layout!=='list')assert.equal(await after.locator('section strong').count(),0)
    await before.locator('h1[data-review-current]').waitFor()
    await after.locator('section[data-review-current]').waitFor()
    assert.equal(await before.locator('section').count(),0)
    if(name==='Музей'){
      assert.equal(await after.locator('section').evaluate(n=>getComputedStyle(n).backgroundColor),'rgb(219, 235, 228)')
      await page.getByLabel('Ширина предпросмотра').selectOption('375')
      await page.waitForFunction(()=>document.querySelector('iframe[title="Сайт после изменений"]').style.width==='375px')
      assert.ok(await after.locator('html').evaluate(n=>n.scrollWidth<=n.clientWidth))
    }
    if(layout==='faq'){
      await after.locator('summary').first().click()
      await after.getByText('Во дворе').waitFor()
    }
    await click('Принять правку №1')
    await working.locator(rows).nth(1).waitFor()
    await click('Откатить')
    await click('Подтвердить откат')
    await working.locator('section').waitFor({state:'detached'})
    await working.getByText(title,{exact:true}).waitFor()
    console.log('OK',name,layout)
  }
})
