// UI smoke test. Test editor, isolated home. No use of the operator's browser profile.
const {chromium}=require('playwright-core')
const {spawn}=require('node:child_process')
const fs=require('node:fs'),path=require('node:path'),os=require('node:os')
const assert=require('node:assert/strict')
const local=process.argv.includes('--local')
const port=local?8784:8787
const origin='http://127.0.0.1:'+port
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'open-city-'))
const delay=ms=>new Promise(r=>setTimeout(r,ms))
async function main(run,expected=()=>false){
  const python=process.platform==='win32'?'backend/.venv/Scripts/python.exe':'backend/.venv/bin/python'
  const proc=spawn(python,['-B','backend/start_mvp.py',...(local?['local','--picker','--running-ollama']:['test','--picker'])],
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
      url=buffer.split(/\s+/).find(s=>s.startsWith(origin+'/#'))
      if(url && await fetch(url).then(r=>r.ok).catch(()=>false))break
      if(proc.exitCode!==null)throw Error('MVP not running')
      await delay(150)
    }
    assert.ok(url,'Check backend/.venv, dist and port '+port)
    browser=await chromium.launch({headless:true,channel:process.platform==='win32'?'msedge':undefined})
    page=await browser.newPage({viewport:{width:1380,height:910}})
    page.setDefaultTimeout(8500)
    await page.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort())
    page.on('pageerror',e=>errors.push(e.name))
    page.on('response',r=>{if(r.status()>=400 && !expected(r)) errors.push('HTTP '+r.status())})
    const click=name=>page.getByRole('button',{name,exact:true}).click()
    const frame=page.frameLocator('iframe[title="Выбор элемента"]:visible')

    const transfer=async()=>{await click('Перенести в карточку');await page.locator('dialog').waitFor({state:'detached'})}
    await page.goto(url)
    await page.locator('.examples button').first().waitFor()
    console.log('OK startup')
    await run({python,temp,page,frame,transfer,click,local})
    assert.deepEqual(errors,[])
  }catch(e){
    console.error('Browser errors:',errors)
    throw e
  }finally{
    if(browser)await browser.close()
    if(proc.pid && proc.exitCode===null){proc.kill();await new Promise(r=>proc.once('close',r))}
    fs.rmSync(temp,{recursive:true,force:true,maxRetries:4})
  }
}
module.exports=(run,expected)=>main(run,expected).catch(e=>{console.error(e.message.replace(/#[\w-]{25,}/g,'#private').replace(/\/view\/[^/]+/g,'/view/private'));process.exitCode=1})
