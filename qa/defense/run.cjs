const assert = require('node:assert/strict')
const fs = require('node:fs/promises')
const net = require('node:net')
const os = require('node:os')
const path = require('node:path')
const { spawn, spawnSync } = require('node:child_process')
const { once } = require('node:events')
const { setTimeout: delay } = require('node:timers/promises')
const { runScenarios, stages } = require('./scenarios.cjs')

const root = path.resolve(__dirname, '../..')
const [mode, ...options] = process.argv.slice(2)
const manual = options.includes('--manual')
const local = mode === 'local'
const port = local ? 8794 : 8797
const origin = 'http://127.0.0.1:' + port
const expectedMode = local ? 'local-qwen3:8b' : 'test'
const tempPrefix = path.join(os.tmpdir(), 'open-city-defense-')
const results = new Map()

function record(id, status, actual) {
  results.set(id, status)
  console.log(`[${status}] ${id} · Ожидание: ${stages[id]}. Факт: ${actual}`)
}

function diagnostic(error) {
  const firstLine = String(error.message || error).split(/\r?\n/, 1)[0]
  return firstLine
    .split(os.tmpdir()).join('[временная папка]')
    .split(os.homedir()).join('[личная папка]')
    .replace(/https?:\/\/[^\s]+/g, '[адрес скрыт]')
    .replace(/\/view\/[^/\s]+/g, '/view/[скрыто]')
    .replace(/#[\w-]{25,}/g, '#[скрыто]')
    .slice(0, 350)
}

async function step(id, action) {
  try {
    record(id, 'пройдено', await action())
  } catch (error) {
    record(id, 'ошибка', diagnostic(error))
    throw error
  }
}

async function checkPort() {
  const listener = net.createServer()
  listener.listen({ host: '127.0.0.1', port, exclusive: true })
  try {
    await once(listener, 'listening')
  } catch (error) {
    if (error.code === 'EADDRINUSE') throw Error(`Порт ${port} занят. Действующий кабинет оставлен в работе.`)
    throw error
  }
  await new Promise((resolve, reject) => listener.close(error => error ? reject(error) : resolve()))
}

async function localAvailability() {
  try {
    const response = await fetch('http://127.0.0.1:11434/api/tags', {
      signal: AbortSignal.timeout(3000), redirect: 'error',
    })
    if (!response.ok) return 'Ollama вернула HTTP ' + response.status
    const { models } = await response.json()
    return models?.some(model => model.name === 'qwen3:8b') ? '' : 'В Ollama отсутствует qwen3:8b'
  } catch {
    return 'Ollama недоступна на 127.0.0.1:11434'
  }
}

async function start(temp, resources, signal) {
  await checkPort()
  const python = path.join(root, 'backend/.venv',
    process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
  await fs.access(python).catch(() => { throw Error('Создайте backend/.venv и установите зависимости') })
  await fs.access(path.join(root, 'dist/index.html')).catch(() => { throw Error('Сначала выполните npm run build') })
  const child = resources.child = spawn(python, ['-B', path.join(__dirname, 'launch.py'), mode, temp], {
    cwd: root, windowsHide: true, env: { ...process.env, PYTHONUTF8: '1' },
    stdio: ['ignore', 'pipe', 'pipe'],
  })
  let output = '', fatal = '', spawnError
  let startupState = 'лаунчер не объявил адрес'
  child.stdout.on('data', chunk => { output = (output + chunk.toString()).slice(-8192) })
  child.stderr.on('data', chunk => { fatal = (fatal + chunk.toString()).slice(-8192) })
  child.on('error', error => { spawnError = error })
  for (let retry = 0; retry < 120; retry++) {
    signal.throwIfAborted()
    if (spawnError) throw Error('Не удалось запустить Python: ' + spawnError.code)
    if (child.exitCode !== null || child.signalCode !== null) {
      const errorType = fatal.match(/^\w*(?:Error|Exception):/gm)?.at(-1)?.slice(0, -1)
      const reason = fatal.includes(`Порт ${port} занят`) ? `порт ${port} занят` : errorType || 'код ' + child.exitCode
      throw Error('Сервер завершился при запуске: ' + reason)
    }
    const link = output.split(/\s+/).find(value => value.startsWith(origin + '/#'))
    if (link) {
      const response = await fetch(origin + '/api/home', {
        headers: { 'X-MVP': new URL(link).hash.slice(1) },
        signal: AbortSignal.timeout(1500), redirect: 'error',
      }).catch(() => null)
      if (response?.ok) return { link, info: await response.json() }
      startupState = response ? 'HTTP ' + response.status : 'нет ответа на локальном порту'
      if (response?.status >= 400) {
        const errorType = fatal.match(/^\w*(?:Error|Exception):/gm)?.at(-1)?.slice(0, -1)
        if (errorType) startupState += ', ' + errorType
      }
    }
    await delay(250, undefined, { signal })
  }
  throw Error('Свой кабинет не ответил на запрос с кодом доступа: ' + startupState)
}

async function cleanup(resources, temp) {
  try {
    await resources.browser?.close()
  } finally {
    const child = resources.child
    if (child?.pid && child.exitCode === null && child.signalCode === null) {
      const closed = once(child, 'close')
      if (process.platform === 'win32') {
        // The Windows venv executable can be a redirector with a child Python.
        const stopped = spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { windowsHide: true })
        if (stopped.status !== 0 && child.exitCode === null) child.kill()
      } else {
        child.kill('SIGTERM')
      }
      await closed
    }
    await fs.rm(temp, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
  }
}

async function main() {
  assert.ok(['test', 'local'].includes(mode) && options.every(arg => arg === '--manual'),
    'Команда: node qa/defense/run.cjs test|local [--manual]')
  console.log(`Режим: ${expectedMode} · ${manual ? 'ручная репетиция' : 'имитация действий модератора'} · временные данные`)
  if (local) {
    const unavailable = await localAvailability()
    if (unavailable) {
      record('startup', 'не проверено', unavailable)
      process.exitCode = 2
      return
    }
  }
  const { chromium } = require('playwright-core')
  const abort = new AbortController()
  const stop = () => abort.abort(Error('Репетиция остановлена пользователем'))
  process.once('SIGINT', stop)
  process.once('SIGTERM', stop)
  const temp = await fs.mkdtemp(tempPrefix)
  const resources = {}
  try {
    let session
    await step('startup', async () => {
      session = await start(temp, resources, abort.signal)
      assert.equal(session.info.mode, expectedMode, 'Кабинет подменил выбранный режим')
      assert.equal(session.info.defense, true, 'Кабинет не в профиле защиты')
      assert.equal(session.info.tasks.length, 0, 'Кабинет открыл непустую базу')
      const browser = resources.browser = await chromium.launch({
        headless: !manual,
        ...(process.platform === 'win32' ? { channel: 'msedge' } : {}),
      })
      const context = await browser.newContext({ viewport: { width: 1380, height: 910 }, serviceWorkers: 'block' })
      await context.route('**/*', route => new URL(route.request().url()).origin === origin
        ? route.continue() : route.abort())
      session.page = await context.newPage()
      session.page.setDefaultTimeout(10000)
      await session.page.goto(session.link)
      await session.page.getByRole('button', { name: 'T1', exact: true }).waitFor()
      return 'Свой кабинет, пустая история, профиль защиты и браузер без личного профиля'
    })
    if (manual) {
      console.log('Решения и ответы вводите сами. Закройте окно браузера или нажмите Ctrl+C для завершения.')
      await new Promise(resolve => {
        abort.signal.addEventListener('abort', resolve, { once: true })
        resources.browser.once('disconnected', resolve)
        if (abort.signal.aborted || !resources.browser.isConnected()) resolve()
      })
    } else {
      const data = process.platform === 'darwin' ? 'Library/Application Support/OpenCityMVP' : '.open-city-mvp'
      const site = path.join(temp, data, 'defense-' + mode, 'projects/open-city/site')
      await runScenarios({ ...session, expectedMode, site, local, step, signal: abort.signal })
    }
  } finally {
    process.removeListener('SIGINT', stop)
    process.removeListener('SIGTERM', stop)
    await cleanup(resources, temp)
  }
}

main().catch(error => {
  if (!results.has('startup')) record('startup', 'ошибка', diagnostic(error))
  else if (results.get('startup') !== 'ошибка') console.error('Репетиция остановлена · ' + diagnostic(error))
  process.exitCode = 1
}).finally(() => {
  if (!manual && ['test', 'local'].includes(mode)) {
    for (const id of Object.keys(stages)) {
      if (!results.has(id)) record(id, 'не проверено', 'Этап не выполнялся')
    }
    if ([...results.values()].includes('ошибка')) process.exitCode = 1
  }
})
