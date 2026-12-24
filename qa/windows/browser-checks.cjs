// From repo root after build, with NODE_PATH as in qa/windows/README.md:
// node qa/windows/browser-checks.cjs
const assert = require('node:assert/strict')
const {execFileSync} = require('node:child_process')
const path = require('node:path')

require('./harness.cjs')(async ({page,click,frame,transfer,python,temp,local})=>{
  assert.equal(local,false,'Use the test editor only')
  const panel = page.locator('.page-check')
  const checks = page.getByRole('button',{name:'Проверки',exact:true})
  const code = page.getByRole('button',{name:/Код · Было/})
  const button = 'document.querySelectorAll(".card a.button")[1]'
  let fixtureScript, requests = 0
  page.on('request',request=>{
    if (new URL(request.url()).searchParams.get('measure')==='true') requests++
  })

  // Run a fixture just before the bridge on load, only inside measurement frames.
  async function simulate(change='',both=false) {
    await fixtureScript?.dispose()
    fixtureScript = undefined
    if (!change) return
    fixtureScript = await page.addInitScript({content:`
      if (new URLSearchParams(location.search).get('measure')==='true' &&
          (${both} || location.pathname.includes('/preview/staging/'))) {
        window.addEventListener('load',event=>{
          ${change==='silent' ? 'event.stopImmediatePropagation()' : change}
        },{once:true})
      }
    `})
  }

  async function create(example) {
    await click(example)
    await click('Создать карточку')
    await page.locator('.task-panel').waitFor()
  }
  async function run() {
    await click('Подтвердить карточку')
    await click('Выполнить тест')
    await checks.waitFor()
  }
  async function again(script='',onBoth=false) {
    await code.click()
    await panel.waitFor({state:'detached'})
    await simulate(script,onBoth)
    await checks.click()
  }
  async function expect(state,pattern) {
    await panel.locator('.'+state).filter({hasText:pattern}).waitFor({timeout:13500})
    assert.equal(await panel.locator('iframe').count(),0)
    assert.equal(await page.locator('.review-checks input:checked').count(),0)
    assert.ok(await page.getByText('Тестовый режим без модели.').isVisible())
  }
  async function next() {
    await simulate()
    await click('Закрыть окно')
    await click('Новая задача')
  }
  async function layout(width) {
    await page.setViewportSize({width,height:844})
    await panel.scrollIntoViewIfNeeded()
    for (const selector of ['dialog','.review-checks','.page-check']) {
      assert.ok(await page.locator(selector).evaluate(el=>el.scrollWidth<=el.clientWidth+1),selector)
    }
  }

  await create('T1')
  await run()
  await code.focus()
  await page.keyboard.press('Tab')
  assert.ok(await checks.evaluate(el=>el.matches(':focus-visible') && getComputedStyle(el).outlineStyle!=='none'))
  await page.keyboard.press('Enter')
  await expect('passed',/Новые подписи и прежние ссылки · 6 из 6/)
  await expect('passed',/Нет горизонтальной прокрутки при 375 px/)
  await again(button+'.href="lesson.html?id=2&other=1"')
  await expect('mismatch',/5 из 6/)
  await page.getByLabel('Комментарий').fill('Повторная проверка ссылок')
  await click('Отклонить с комментарием')
  await simulate()
  await click('Выполнить тест')
  await click('Проверки')
  await expect('passed',/Новые подписи и прежние ссылки · 6 из 6/)
  await page.getByRole('button',{name:'Принять правку №2'}).waitFor()
  console.log('OK T1, 375 px, changed URL, keyboard focus, retry without stale result')

  await next()
  await create('T4')
  await run()
  await checks.click()
  await expect('passed',/Ожидалось 6 → 4 → 6, получено 6 → 4 → 6/)
  await layout(1380)
  await layout(375)
  await layout(1380)
  const onChange = body=>'document.querySelector("#catalogFilter").addEventListener("change",function(){'+body+'})'
  await again(onChange('if(this.checked){container.children[1].style.display="none";container.children[2].style.display=""}'))
  await expect('mismatch',/При включении.*получено 6 → 4 → 6.*1, 3, 4, 6/)
  await again(onChange('if(!this.checked)container.lastElementChild.style.display="none"'))
  await expect('mismatch',/После выключения.*6 → 4 → 5/)
  await again(onChange('if(!this.checked)container.prepend(container.lastElementChild)'))
  await expect('mismatch',/После выключения.*6, 1, 2, 3, 4, 5/)
  await again(onChange('if(this.checked)'+button+'.href="lesson.html?id=2&changed=1"'))
  await expect('mismatch',/При включении.*ссылки/)
  await again('LESSONS[2].price=0',true)
  await expect('passed',/Ожидалось 6 → 5 → 6, получено 6 → 5 → 6/)
  await again('LESSONS[0].price=null',true)
  await expect('unavailable',/Нет надёжных данных/)
  await again('document.querySelector("#catalogFilter").remove()')
  await expect('unavailable',/переключатель/)
  await again('silent')
  await panel.getByText('Проверяем страницу…').waitFor()
  assert.deepEqual(await panel.locator('iframe').evaluateAll(nodes=>nodes.map(el=>el.getAttribute('sandbox'))),
    ['allow-scripts','allow-scripts'])
  // A message with the expected opaque origin but a different source must be ignored.
  await page.evaluate(()=>window.dispatchEvent(new MessageEvent('message',{
    origin:'null',source:window,data:{kind:'page-check',width:375,overflow:false,buttons:[]}
  })))
  await expect('unavailable',/Время ожидания истекло/)
  await again()
  await expect('passed',/Состав, порядок и ссылки совпали/)
  await click('Предпросмотр сайта')
  const preview = page.frameLocator('iframe[title="Сайт после изменений"]')
  assert.equal(await preview.locator('#catalogFilter').isChecked(),false)
  await preview.locator('.card:visible').nth(5).waitFor()
  assert.equal(await preview.locator('.card:visible').count(),6)
  const before = page.frameLocator('iframe[title="Сайт до изменений"]')
  await before.locator('.card').first().waitFor()
  assert.equal(await before.locator('#catalogFilter').count(),0)
  console.log('OK T4, changed dataset, equal counts with wrong IDs, restore, order, links, missing data/control, timeout, isolation, layouts')

  await next()
  await create('T2')
  // Synthetic answers exclusively for this temporary test instance.
  const answers = ['Каталог','Далее','Фон #EA5200 у всех кнопок каталога']
  for (const [i,text] of answers.entries()) await page.locator('.questions input').nth(i).fill(text)
  await page.locator('#operation').selectOption('color')
  const fields = {title:'Фон кнопок',page:'Каталог',change:answers[2],before:'Далее',after:'#eA5200',
    expected_result:answers[2],checks:'Фон #EA5200, подписи и ссылки сохранены.'}
  for (const [key,text] of Object.entries(fields)) await page.locator('#'+key).fill(text)
  await run()
  await checks.click()
  await expect('passed',/Фон, подписи и ссылки · 6 из 6.*#EA5200/)
  await again(button+'.style.backgroundColor="rgb(234,82,0)"')
  await expect('passed',/Фон, подписи и ссылки · 6 из 6/)
  await again(button+'.style.backgroundColor="red"')
  await expect('mismatch',/5 из 6.*Кнопка №2.*#FF0000/)
  await again(button+'.textContent="Другая подпись"')
  await expect('mismatch',/5 из 6.*Другая подпись/)
  await again(button+'.href="lesson.html?id=999"')
  await expect('mismatch',/5 из 6.*ссылка изменилась/)
  await again('container.replaceChildren()')
  await expect('unavailable',/Не найдены кнопки/)
  console.log('OK computed CSS color, wrong single background, changed label/link, empty catalogue')

  await next()
  await create('T6')
  await run()
  await simulate('document.body.style.width="900px"')
  await checks.click()
  await expect('mismatch',/горизонтальная прокрутка/)
  await simulate()
  await page.locator('.result-files button:not(.active)').first().click()
  await expect('passed',/Нет горизонтальной прокрутки/)
  assert.equal(await panel.locator('strong').count(),0)
  console.log('OK width reset on page switch, no unrelated catalogue checks')

  await next()
  const previous = requests
  const fixture = path.join(temp,'Парк.zip')
  execFileSync(python,['-c',`import sys,zipfile
with zipfile.ZipFile(sys.argv[1],"w") as z:
 z.writestr("index.html",'<html><head><meta charset="UTF-8"></head><body><h1>Парк</h1></body></html>')`,fixture])
  await page.locator('input[accept=".zip"]').setInputFiles(fixture)
  await page.locator('.sidebar-logo p').filter({hasText:'Парк'}).waitFor()
  await click('Свободный')
  await page.getByLabel('Исходное сообщение').fill('Хочу, чтобы всё было классно')
  await click('Создать карточку')
  // The newer free chat opens the same form through an extra button.
  const openCard = page.getByRole('button',{name:'Открыть карточку',exact:true})
  await openCard.or(page.locator('.questions input').first()).first().waitFor()
  if (await openCard.isVisible()) await openCard.click()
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
  await run()
  await checks.click()
  await page.locator('.review-checks').waitFor()
  assert.equal(await panel.count(),0)
  assert.equal(requests,previous)
  console.log('OK ZIP has no measurement requests or results')
})
