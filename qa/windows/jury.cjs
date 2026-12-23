// UI smoke test. Test editor, isolated home. No use of the operator's browser profile.
const {chromium}=require('playwright-core')
const {spawn}=require('node:child_process')
const fs=require('node:fs'),path=require('node:path'),os=require('node:os')
const assert=require('node:assert/strict')
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'open-city-'))
const delay=ms=>new Promise(r=>setTimeout(r,ms))
async function main(){
  const python=process.platform==='win32'?'backend/.venv/Scripts/python.exe':'backend/.venv/bin/python'
  const proc=spawn(python,['-B','backend/start_mvp.py','test','--picker'],
    {env:{...process.env,PYTHONUTF8:'1',HOME:temp,USERPROFILE:temp}})
  let buffer='',browser,page,startError
  proc.on('error',e=>{startError=e})
  proc.stdout.on('data',d=>buffer+=d)
  proc.stderr.resume()
  const errors=[]
  try {
    let url
    for(let i=0;i<120;i++){
      if(startError)throw startError
      url=buffer.match(/http:\/\/127\.0\.0\.1:8787\/#[\w-]+/)?.[0]
      if(url && await fetch(url).then(r=>r.ok).catch(()=>false))break
      if(proc.exitCode!==null)throw Error('MVP not running')
      await delay(150)
    }
    assert.ok(url,'Check backend/.venv, dist and port 8787')
    browser=await chromium.launch({headless:true,channel:'msedge'})
    page=await browser.newPage({viewport:{width:1380,height:910}})
    page.setDefaultTimeout(8500)
    await page.route('**/*',r=>new URL(r.request().url()).origin==='http://127.0.0.1:8787'?r.continue():r.abort())
    page.on('pageerror',e=>errors.push(e.name))
    page.on('response',r=>{if(r.status()>=400) errors.push('HTTP '+r.status())})
    const click=name=>page.getByRole('button',{name,exact:true}).click()
    const frame=page.frameLocator('iframe[title="Выбор элемента"]:visible')

    const transfer=async()=>{await click('Перенести в карточку');await page.locator('dialog').waitFor({state:'detached'})}
    await page.goto(url)
    await page.locator('.examples button').first().waitFor()
    console.log('OK startup')
    const fixture=path.join(temp,'Парк.zip')
    require('node:child_process').execFileSync(python,['-c',`import sys,zipfile
with zipfile.ZipFile(sys.argv[1],"w") as z:
 z.writestr("Парк/.DS_Store",b"metadata")
 z.writestr("__MACOSX/Парк/._info.html",b"metadata")
 z.writestr("Парк/pages/наш парк.html",'<html><head><meta charset="UTF-8"></head><body style="font:22px system-ui;color:#123e34;margin:5%"><h1>Городской парк</h1><p>Открыт каждый день</p><button>Прогулки</button></body></html>')
 z.writestr("Парк/info.html",'<html><head></head><body><p>Контакты</p></body></html>')`,fixture])
    await page.locator('input[accept=".zip"]').setInputFiles(fixture)
    await page.locator('.sidebar-logo p').filter({hasText:'Парк'}).waitFor()
    assert.equal(await page.locator('.examples button').count(),0)
    assert.equal(await page.locator('.chat-item').count(),0)
    console.log('OK ZIP')
    await click('Свободный')
    await page.getByLabel('Исходное сообщение').fill('Хочу, чтобы всё было классно')
    await click('Создать карточку')
    await page.locator('.questions input').first().waitFor()
    assert.equal(await page.locator('.questions input').count(),3)
    const answers=['Страница парка','Заголовок','Заголовок Парк на берегу']
    for(let i=0;i<3;i++)await page.locator('.questions input').nth(i).fill(answers[i])
    await click('Учесть ответы в карточке')
    await page.getByText(/Ответы учтены/).waitFor()
    assert.equal(await page.locator('#page').inputValue(),'Страница парка')
    assert.equal(await page.locator('#expected_result').inputValue(),answers[2])
    await page.locator('.pick-launch').click()
    await page.getByLabel('Страница сайта').selectOption('pages/наш парк.html')
    await click('Текст страницы')
    await frame.locator('h1[data-pick]').click()
    await page.getByLabel('Новый текст').fill('Парк на берегу')
    await frame.getByText('Парк на берегу',{exact:true}).waitFor()
    await page.locator('.pick-agree input').check()
    await transfer()
    await click('Подтвердить карточку')
    await click('Выполнить тест')
    const check=async(title,value)=>page.frameLocator('iframe[title="'+title+'"]').getByText(value,{exact:true}).waitFor()
    const old='Городской парк',updated='Парк на берегу'
    async function compare(a,b){
      await check('Сайт до изменений',a)
      await check('Сайт после изменений',b)
    }
    await compare(old,updated)
    await click('Принять правку №1')
    await check('Рабочая версия',updated)
    async function overview(values){
      await click('Обзор сайта')
      await page.locator('.metrics dd').first().waitFor()
      assert.deepEqual(await page.locator('.metrics dd').allTextContents(),values)
      const summary=page.locator('.customer-report summary')
      await summary.waitFor()
      assert.ok((await summary.innerText()).endsWith('· '+values[1]))
    }
    const accepted=['1','1','0','0','1','1','0']
    await overview(accepted)
    await click('Закрыть окно')
    console.log('OK accept')
    await click('Откатить')
    await compare(updated,old)
    await click('Подтвердить откат')
    await check('Рабочая версия',old)
    await overview(['1','0','0','1','0','1','0'])
    await click('Закрыть окно')
    console.log('OK rollback')
    await click('Отменить откат')
    await compare(old,updated)
    await click('Подтвердить возврат')
    await check('Рабочая версия',updated)
    await page.reload()
    await check('Рабочая версия',updated)
    console.log('OK restore')
    await overview(accepted)
    await page.locator('.customer-report summary').click()
    const [download]=await Promise.all([page.waitForEvent('download'),click('Скачать отчёт (.txt)')])
    const report=fs.readFileSync(await download.path(),'utf8')
    assert.match(report,/Как проверить/)
    assert.match(report,/Хочу, чтобы всё было классно/)
    assert.ok(report.includes(updated))
    assert.equal(download.suggestedFilename(),'Отчёт по правкам.txt')
    console.log('OK TXT')
    await click('Закрыть окно')
    await click('Все сайты')
    await page.getByLabel('Поиск сайта').fill('ОТКРЫТЫЙ')
    await page.locator('.folder-option').click()
    await page.locator('.examples button').first().waitFor()
    await overview(['0','0','0','0','0','—','0'])
    assert.equal(await page.locator('.project-link').count(),0)
    await click('Закрыть окно')
    assert.equal(await page.locator('.chat-item').count(),0)
    await click('Парк')
    await page.locator('.sidebar-logo p').filter({hasText:'Парк'}).waitFor()
    await overview(accepted)
    await page.locator('.project-link').first().click()
    await check('Рабочая версия',updated)
    assert.deepEqual(errors,[])
    console.log('OK isolation and stats')
  }catch(e){
    console.error('Browser errors:',errors)
    throw e
  }finally{
    if(browser)await browser.close()
    if(proc.pid && proc.exitCode===null){proc.kill();await new Promise(r=>proc.once('close',r))}
    fs.rmSync(temp,{recursive:true,force:true,maxRetries:4})
  }
}
main().catch(e=>{console.error(e.message.replace(/#[\w-]{25,}/g,'#private'));process.exitCode=1})
