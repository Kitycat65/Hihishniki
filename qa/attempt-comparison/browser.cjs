const assert = require('node:assert/strict')
const { spawn, execFileSync, spawnSync } = require('node:child_process')
const { once } = require('node:events')
const fs = require('node:fs/promises')
const net = require('node:net')
const os = require('node:os')
const path = require('node:path')
const { setTimeout: delay } = require('node:timers/promises')
const { chromium } = require('playwright-core')

const root = path.resolve(__dirname, '../..')
const port = 8787
const origin = 'http://127.0.0.1:' + port
const python = path.join(root, process.platform === 'win32' ? 'backend/.venv/Scripts/python.exe' : 'backend/.venv/bin/python')
const windows = process.platform === 'win32'

// Keep the shared launcher and real TestEditor. Only the data directory is private.
const launch = `
from pathlib import Path
import runpy
import sys

class FixturePath(type(Path())):
    @classmethod
    def home(cls):
        return folder

folder = Path(sys.argv[1]).resolve(strict=True)
sys.path.insert(0, "backend")
main = runpy.run_path("backend/start_mvp.py")["main"]
main.__globals__["Path"] = FixturePath
sys.argv = ["backend/start_mvp.py", "test", "--picker"]
main()
`

async function checkPort() {
  const listener = net.createServer()
  listener.listen({ host: '127.0.0.1', port, exclusive: true })
  await once(listener, 'listening').catch(error => {
    if (error.code === 'EADDRINUSE') throw Error('Порт 8787 занят. Проверка не подключалась к действующему кабинету.')
    throw error
  })
  await new Promise(resolve => listener.close(resolve))
}

async function ready(server) {
  let stdout = '', stderr = '', startError
  server.stdout.on('data', chunk => { stdout = (stdout + chunk.toString()).slice(-4096) })
  server.stderr.on('data', chunk => { stderr = (stderr + chunk.toString()).slice(-4096) })
  server.on('error', error => { startError = error })
  for (let count = 0; count < 160; count++) {
    if (startError) throw Error('Не удалось запустить Python: ' + startError.code)
    if (server.exitCode !== null || server.signalCode !== null) {
      const errorType = stderr.match(/^\w*(?:Error|Exception):/gm)?.at(-1)?.slice(0, -1)
      throw Error('Кабинет завершился при запуске · ' + (errorType ?? server.exitCode))
    }
    const url = stdout.split(/\s+/).find(text => text.startsWith(origin + '/#'))
    if (url) {
      const response = await fetch(origin + '/api/home', {
        headers: { 'X-MVP': new URL(url).hash.slice(1) },
        signal: AbortSignal.timeout(800), redirect: 'error',
      }).catch(() => undefined)
      if (response?.ok) {
        const info = await response.json()
        assert.equal(info.mode, 'test')
        assert.deepEqual(info.tasks, [])
        return url
      }
    }
    await delay(250)
  }
  throw Error('Новый кабинет не ответил на запрос с локальным кодом доступа')
}

async function realT1(page) {
  const btn = name => page.getByRole('button', { name, exact: true })
  const click = name => btn(name).click()
  const panel = page.getByRole('region', { name: 'Что изменилось после замечания' })
  const dialog = page.getByRole('dialog')
  const posts = []
  page.on('request', request => {
    if (request.method() === 'POST') posts.push(new URL(request.url()).pathname)
  })
  await click('T1')
  const [created] = await Promise.all([
    page.waitForResponse(response => response.request().method() === 'POST'
      && new URL(response.url()).pathname === '/api/tasks'),
    click('Создать карточку'),
  ])
  const { id } = await created.json()
  await click('Подтвердить карточку')
  await click('Выполнить тест')
  await dialog.locator('.code-added').first().waitFor()
  assert.equal(await panel.count(), 0)
  await dialog.getByLabel('Комментарий').fill('Сохраните адрес всех шести кнопок.')
  await click('Отклонить с комментарием')
  await dialog.waitFor({ state: 'detached' })
  await click('Выполнить тест')
  await panel.getByText('Результат совпадает с попыткой №1', { exact: true }).waitFor()
  await dialog.getByLabel('Комментарий').fill('Сверьте подпись и оставьте предыдущие ссылки.')
  await click('Отклонить с комментарием')
  await dialog.waitFor({ state: 'detached' })
  await click('Выполнить тест')
  await panel.getByText('Результат совпадает с попыткой №2', { exact: true }).waitFor()
  await panel.getByText('Сверьте подпись и оставьте предыдущие ссылки.', { exact: true }).waitFor()
  const select = panel.getByLabel('Сравнить с отклонённой попыткой')
  const options = await select.locator('option').allTextContents()
  assert.ok(options[0].startsWith('№2 · ') && options[1].startsWith('№1 · '))
  const count = posts.length
  await select.focus()
  await page.keyboard.press('End')
  await panel.getByText('Результат совпадает с попыткой №1', { exact: true }).waitFor()
  await panel.getByText('Сохраните адрес всех шести кнопок.', { exact: true }).waitFor()
  assert.equal(posts.length, count, 'Выбор между попытками вызвал POST')
  assert.match(await dialog.locator('.code-removed').first().textContent(), /Далее/)
  assert.match(await dialog.locator('.code-added').first().textContent(), /Открыть карточку/)
  await click('Предпросмотр сайта')
  await page.frameLocator('iframe[title="Сайт до изменений"]').getByText('Далее', { exact: true }).first().waitFor()
  await page.frameLocator('iframe[title="Сайт после изменений"]').getByText('Открыть карточку', { exact: true }).first().waitFor()
  assert.equal(await btn('Принять правку №3').isEnabled(), true)
  await click('Закрыть окно')
  await click('Журнал')
  await click('Сравнить код №2')
  await panel.getByText('Результат совпадает с попыткой №1', { exact: true }).waitFor()
  assert.equal(await select.count(), 0)
  assert.equal(await panel.getByText(/Сверьте подпись/).count(), 0)
  assert.equal(await dialog.getByRole('button', { name: /Принять правку/ }).count(), 0)
  await click('Вернуться в журнал')
  await click('Сравнить код №1')
  await dialog.locator('.code-added').first().waitFor()
  assert.equal(await panel.count(), 0)
  await click('Закрыть окно')
  console.log('OK · TestEditor, три попытки, оба замечания, архив, код и предпросмотр')
  return page.evaluate(async taskId => {
    const response = await fetch('/api/tasks/' + taskId, { headers: { 'X-MVP': sessionStorage.getItem('mvp') } })
    return response.json()
  }, id)
}

async function syntheticArchive(browser, url, template) {
  const page = await browser.newPage({ viewport: { width: 1380, height: 900 } })
  page.setDefaultTimeout(10000)
  const id = 9900
  const title = 'Синтетическое сравнение'
  const original = 'Исходный текст\n'
  const middle = Array.from({ length: 10 }, (_, index) => 'Контекст ' + index + '\n').join('')
  const previous = 'Старая подпись\n' + middle + 'Прежняя строка\n'
  const current = '<img id="unsafe-fixture"> Новая подпись\n' + middle + 'длиннаястрока'.repeat(90)
  const fixture = template.attempts.map((attempt, index) => ({
    ...attempt, id: id + index + 1, decision: index === 2 ? 'accepted' : 'rejected',
    comment: index === 1 ? 'длинноезамечание'.repeat(92) : 'Синтетический комментарий',
    file_diffs: [{
      ...attempt.file_diffs[0], before: original, after: index === 2 ? current : previous,
      rows: [[0, 0]],
    }],
  }))
  const task = { ...template, id, title, status: 'accepted', attempts: fixture }
  const requests = []
  await page.route('**/*', async route => {
    const target = new URL(route.request().url())
    if (target.origin !== origin) return route.abort()
    if (route.request().method() !== 'GET') {
      requests.push(target.pathname)
      return route.abort()
    }
    if (target.pathname === '/api/home') {
      const home = await (await route.fetch()).json()
      return route.fulfill({ json: { ...home, tasks: [{ id, title, project_id: task.project_id, status: task.status }] } })
    }
    if (target.pathname === '/api/tasks/' + id) return route.fulfill({ json: task })
    return route.continue()
  })
  try {
    await page.goto(url)
    await page.getByRole('button', { name: new RegExp(title) }).click()
    await page.getByRole('button', { name: 'Журнал', exact: true }).click()
    await page.getByRole('button', { name: 'Сравнить код №3', exact: true }).click()
    const dialog = page.getByRole('dialog')
    const panel = dialog.getByRole('region', { name: 'Что изменилось после замечания' })
    await panel.getByText('Есть изменения', { exact: true }).waitFor()
    const summary = panel.getByText('Разница между попытками', { exact: true })
    await panel.locator('blockquote').focus()
    await page.keyboard.press('Tab')
    assert.equal(await summary.evaluate(node => node === document.activeElement
      && node.matches(':focus-visible') && getComputedStyle(node).outlineStyle !== 'none'), true,
    'Tab должен поставить видимый фокус на раскрываемую разницу')
    await page.keyboard.press('Enter')
    await panel.getByText('Фрагмент 1 из 2', { exact: true }).waitFor()
    await panel.getByText('<img id="unsafe-fixture"> Новая подпись', { exact: false }).waitFor()
    assert.equal(await page.locator('#unsafe-fixture').count(), 0)
    for (const width of [1380, 375]) {
      await page.setViewportSize({ width, height: 900 })
      assert.equal(await dialog.evaluate(node => node.scrollWidth <= node.clientWidth + 1), true,
        'В сравнении появилась горизонтальная прокрутка при ' + width)
      assert.equal(await panel.evaluate(node => node.scrollWidth <= node.clientWidth + 1), true,
        'Панель сравнения вышла за рамки при ' + width)
    }
    await panel.getByRole('button', { name: 'Следующий фрагмент' }).focus()
    await page.keyboard.press('Enter')
    await panel.getByText('Фрагмент 2 из 2', { exact: true }).waitFor()
    await panel.getByText('… строка сокращена', { exact: true }).waitFor()
    await panel.getByText('без переноса', { exact: true }).waitFor()
    await panel.getByRole('button', { name: 'Предыдущий фрагмент' }).click()
    await panel.getByText('Фрагмент 1 из 2', { exact: true }).waitFor()
    assert.deepEqual(requests, [], 'Синтетический архив попытался отправить изменение')
    console.log('OK · синтетический архив, строки и фрагменты, клавиатура и фокус, длинный текст, 375 и 1380 px')
  } finally { await page.context().close() }
}

async function reviewGate(page, folder) {
  const click = name => page.getByRole('button', { name, exact: true }).click()
  const fixture = path.join(folder, 'Учебные страницы.zip')
  execFileSync(python, ['-c', `import sys, zipfile
with zipfile.ZipFile(sys.argv[1], "w") as archive:
    for name in ("index.html", "pages/фестивали.html"):
        archive.writestr(name, '<html><head><meta charset="utf-8"></head><body><h1>' + name + '</h1><p>Вход</p></body></html>')`, fixture])
  await click('Новая задача')
  await page.locator('input[accept=".zip"]').setInputFiles(fixture)
  await page.locator('.sidebar-logo p').filter({ hasText: 'Учебные страницы' }).waitFor()
  // Prepare a confirmed two-file fixture using the same API as test_explicit_copies_across_pages.
  const headers = { 'X-MVP': await page.evaluate(() => sessionStorage.getItem('mvp')) }
  const call = async (endpoint, data) => {
    const response = await page.request.fetch(origin + '/api/' + endpoint, {
      headers, method: data === undefined ? 'GET' : 'POST', data,
    })
    const body = await response.json()
    assert.ok(response.ok(), `Подготовка ${endpoint} · HTTP ${response.status()} · ${JSON.stringify(body.detail ?? '')}`)
    return body
  }
  const { sites } = await call('home')
  const project = sites.find(site => site.name === 'Учебные страницы')
  assert.ok(project, 'Учебный ZIP не найден')
  const task = await call('tasks', { text: 'Измените подпись «Вход» на нескольких страницах.', project_id: project.id })
  const options = await call(`tasks/${task.id}/elements?unified=true`)
  const ids = ['index.html', 'pages/фестивали.html'].map(name =>
    options.pages.find(item => item.name === name).targets.find(item => item.content === 'Вход').id)
  const title = 'Проверка двух страниц'
  const confirmed = await call(`tasks/${task.id}/confirm`, {
    title, page: 'index.html', before: 'Текст · Вход', after: 'Купить билет', operation: 'visual',
    change: 'Изменить подпись на двух страницах', expected_result: 'Обе подписи изменены.',
    acceptance_checks: ['Обе страницы содержат новую подпись.'],
    answers: Object.fromEntries(task.questions.map(question => [question, 'Тестовый ответ · две учебные страницы'])),
    visual: { revision: options.revision, target: ids[0], copies: ids.slice(1), effect: 'content' },
    approved_targets: ids,
  })
  assert.equal(confirmed.human_confirmed, true)
  await page.reload()
  await page.locator('.chat-item').filter({ hasText: title }).click()
  const dialog = page.getByRole('dialog')
  for (const comment of ['Проверьте обе страницы.', 'Проверьте прежний контекст каждой замены.']) {
    await click('Выполнить тест')
    await dialog.getByLabel('Комментарий').fill(comment)
    await click('Отклонить с комментарием')
    await dialog.waitFor({ state: 'detached' })
  }
  await click('Выполнить тест')
  const accept = dialog.getByRole('button', { name: 'Принять правку №3' })
  const panel = dialog.getByRole('region', { name: 'Что изменилось после замечания' })
  await panel.getByText('Результат совпадает с попыткой №2', { exact: true }).waitFor()
  assert.equal(await accept.isDisabled(), true)
  const baseline = panel.getByLabel('Сравнить с отклонённой попыткой')
  await baseline.selectOption({ index: 1 })
  await panel.getByText('Результат совпадает с попыткой №1', { exact: true }).waitFor()
  assert.equal(await accept.isDisabled(), true)
  const files = dialog.locator('.result-files button')
  assert.equal(await files.count(), 2)
  await dialog.locator('.file-check input').check()
  assert.equal(await accept.isDisabled(), true)
  await files.nth(1).click()
  assert.equal(await dialog.locator('.file-check input').isChecked(), false)
  await dialog.locator('.file-check input').check()
  assert.equal(await accept.isEnabled(), true)
  console.log('OK · приёмка по-прежнему требует просмотра обоих файлов')
}

async function main() {
  await checkPort()
  const folder = await fs.mkdtemp(path.join(os.tmpdir(), 'open-city-attempt-'))
  const server = spawn(python, ['-B', '-c', launch, folder], {
    cwd: root, windowsHide: true, env: { ...process.env, PYTHONUTF8: '1' },
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  let browser
  try {
    const url = await ready(server)
    browser = await chromium.launch({ headless: true, channel: windows ? 'msedge' : undefined })
    const page = await browser.newPage({ viewport: { width: 1380, height: 900 } })
    page.setDefaultTimeout(10000)
    const errors = []
    await page.route('**/*', route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort())
    page.on('pageerror', error => errors.push(error.name))
    await page.goto(url)
    const template = await realT1(page)
    const checks = await Promise.allSettled([syntheticArchive(browser, url, template), reviewGate(page, folder)])
    const failure = checks.find(result => result.status === 'rejected')
    if (failure) throw failure.reason
    assert.deepEqual(errors, [])
  } finally {
    try { await browser?.close() } finally {
      if (server.pid && server.exitCode === null && server.signalCode === null) {
        const closed = once(server, 'close')
        if (windows) spawnSync('taskkill', ['/PID', String(server.pid), '/T', '/F'], { windowsHide: true })
        else server.kill('SIGTERM')
        await closed
      }
      await fs.rm(folder, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
    }
  }
}

main().catch(error => {
  console.error(error.message.split(/\r?\n/).slice(0, 10).join('\n')
    .replace(/https?:\/\/\S+/g, '[локальный адрес]').replace(/\/view\/[^/\s]+/g, '/view/[скрыто]'))
  process.exitCode = 1
})
