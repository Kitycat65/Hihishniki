const assert = require('node:assert/strict')
const { execFileSync } = require('node:child_process')
const fs = require('node:fs/promises')
const path = require('node:path')
const t2 = require('./t2.test-data.json')

const stages = {
  startup: 'изолированный кабинет в явно выбранном профиле защиты',
  scope: 'виден только «Открытый город», импорт ZIP закрыт',
  'T1 gate': 'без подтверждения карточки редактор не стартует',
  'T1 review': 'сравнение показывает ровно смену подписи, рабочий сайт и Git прежние',
  'T1 accept': 'после просмотра и приёмки изменены шесть подписей, ссылки сохранены',
  'T1 journal': 'исходный запрос, подтверждение, просмотр и приёмка видны после перезагрузки',
  'T1 rollback': 'откат после предпросмотра восстанавливает все байты новым коммитом',
  'T2 gate': 'открытые вопросы блокируют редактор, уточнение учитывается отдельно',
  'T2 draft': 'тестовые ответы заполнены, карточка подтверждена, черновик ждёт приёмки',
  'Retry draft': 'две попытки разных ID, комментарий сохранён, повтор сравнивается с первым',
  'Retry stale': 'отклонённую попытку нельзя принять вместо текущей',
  'T7 gate': 'запрещённая заявка не доходит до редактора',
}

const links = Array.from({ length: 6 }, (_, index) => 'lesson.html?id=' + (index + 1))
const labelBefore = 'Далее'
const labelAfter = 'Открыть карточку'
const retryComment = 'Сверьте все шесть прежних адресов. Оставьте новую подпись и не меняйте ссылки.'
const kinds = task => task.journal.map(event => event.kind)
const runs = task => kinds(task).filter(kind => kind === 'agent_run_started').length

async function snapshot(site) {
  const files = {}
  async function visit(relative = '') {
    const entries = await fs.readdir(path.join(site, relative), { withFileTypes: true })
    for (const entry of entries) {
      if (entry.name === '.git' && !relative) continue
      const name = relative ? relative + '/' + entry.name : entry.name
      if (entry.isDirectory()) await visit(name)
      else {
        assert.ok(entry.isFile(), 'В учебном сайте появился файл необычного типа')
        files[name] = await fs.readFile(path.join(site, name))
      }
    }
  }
  await visit()
  return files
}

function gitHead(site) {
  return execFileSync('git', ['-C', site, 'rev-parse', 'HEAD'], { encoding: 'utf8' }).trim()
}

async function runScenarios({ page, info, site, local, expectedMode, step, signal }) {
  const button = name => page.getByRole('button', { name, exact: true })
  const click = name => button(name).click()
  const dialog = page.getByRole('dialog')
  const journal = dialog.locator('.journal')
  const api = (suffix, body) => page.evaluate(async ({ suffix, body }) => {
    const response = await fetch('/api/' + suffix, {
      headers: { 'X-MVP': sessionStorage.getItem('mvp'), 'Content-Type': 'application/json' },
      method: body === undefined ? 'GET' : 'POST',
      body: JSON.stringify(body),
    })
    return { status: response.status, data: await response.json() }
  }, { suffix, body })
  const getTask = async task => {
    const response = await api('tasks/' + task.id)
    assert.equal(response.status, 200, 'Не удалось прочитать состояние задачи')
    return response.data
  }
  async function clickPost(name, endpoint, timeout = 10000) {
    const [response] = await Promise.all([
      page.waitForResponse(item => item.request().method() === 'POST'
        && new URL(item.url()).pathname === '/api/' + endpoint, { timeout }),
      click(name),
    ])
    const body = await response.json()
    if (!response.ok()) {
      const reason = typeof body.detail === 'string' ? body.detail : body.detail?.message
      throw Error(`${name} · HTTP ${response.status()}${reason ? ' · ' + reason : ''}`)
    }
    return body
  }
  async function choose(example, requestMode = 'Строгий') {
    await click('Новая задача')
    await click(requestMode)
    await click(example)
    const task = await clickPost('Создать карточку', 'tasks')
    assert.equal(task.source_message_id, example, 'Открыт другой пример')
    await page.locator('.task-panel').waitFor()
    return task
  }
  async function closeDialog() {
    await click('Закрыть окно')
    await dialog.waitFor({ state: 'detached' })
  }
  async function readButtons(title, caption, color) {
    const buttons = page.frameLocator(`iframe[title="${title}"]`).locator('.card a.button')
    await buttons.first().waitFor()
    assert.deepEqual(await buttons.allTextContents(), Array(6).fill(caption), 'Подписи шести кнопок')
    assert.deepEqual(await buttons.evaluateAll(nodes => nodes.map(node => node.getAttribute('href'))),
      links, 'Ссылки шести кнопок')
    if (color) {
      assert.deepEqual(await buttons.evaluateAll(nodes => nodes.map(node => getComputedStyle(node).backgroundColor)),
        Array(6).fill(color), 'Цвет шести кнопок')
    }
  }
  async function compareLabelDiff() {
    const removed = dialog.locator('.code-removed')
    const added = dialog.locator('.code-added')
    await removed.first().waitFor()
    await added.first().waitFor()
    assert.ok((await removed.allTextContents()).some(line => line.includes(labelBefore)), 'В коде нет исходной подписи')
    assert.ok((await added.allTextContents()).some(line => line.includes(labelAfter)), 'В коде нет новой подписи')
    await click('Предпросмотр сайта')
    await readButtons('Сайт до изменений', labelBefore)
    await readButtons('Сайт после изменений', labelAfter)
  }
  async function confirm(task) {
    const state = await clickPost('Подтвердить карточку', 'tasks/' + task.id + '/confirm')
    assert.equal(state.status, 'confirmed')
    assert.equal(state.human_confirmed, true)
    assert.equal(state.unresolved_critical_questions.length, 0)
    assert.equal(state.attempts.length, 0, 'Подтверждение само запустило редактор')
    return state
  }
  async function generate(task, number) {
    const name = local ? number === 1 ? 'Передать агенту' : 'Повторить попытку' : 'Выполнить тест'
    const state = await clickPost(name, 'tasks/' + task.id + '/run', local ? 600000 : 15000)
    assert.equal(state.status, 'review')
    assert.equal(state.attempts.length, number)
    const attempt = state.attempts.at(-1)
    assert.equal(attempt.number, number)
    assert.equal(attempt.mode, expectedMode, 'Попытка выполнена другим редактором')
    assert.equal(attempt.decision, 'pending')
    await dialog.waitFor()
    return attempt
  }
  async function blocked(task) {
    assert.equal(await button(local ? 'Передать агенту' : 'Выполнить тест').count(), 0)
    const probe = await api('tasks/' + task.id + '/run', {})
    assert.equal(probe.status, 409, 'Сервер разрешил запуск без подтверждения')
    const state = await getTask(task)
    assert.equal(state.attempts.length, 0, 'Создана попытка без подтверждения')
    assert.equal(runs(state), 0, 'Журнал фиксирует запуск без подтверждения')
  }
  async function visibleText(parent, text) {
    await parent.getByText(text, { exact: true }).waitFor()
  }
  const pageErrors = []
  page.on('pageerror', error => pageErrors.push(error.name))
  async function group(action) {
    signal.throwIfAborted()
    try {
      await action()
    } catch {
      signal.throwIfAborted()
      // Reload the same private page so independent scenarios still get a chance to run.
      await page.reload()
      await button('Новая задача').waitFor()
    }
  }

  const original = await snapshot(site)
  const originalHead = gitHead(site)
  async function unchanged() {
    assert.ok(await snapshot(site).then(current => Object.keys(current).length === Object.keys(original).length
      && Object.entries(original).every(([name, data]) => current[name]?.equals(data))),
    'Изменилось содержимое рабочего сайта')
  }

  await group(() => step('scope', async () => {
    assert.deepEqual(info.sites.map(item => item.slug), ['open-city'])
    await visibleText(page, 'Защита · учебный сайт')
    assert.equal(await page.locator('input[accept=".zip"]').count(), 0)
    const upload = await api('projects/upload', {})
    assert.ok([404, 405].includes(upload.status), 'POST импорта вернул неожиданный HTTP ' + upload.status)
    return 'Один учебный сайт, кнопки загрузки нет, POST импорта вернул ' + upload.status
  }))

  await group(async () => {
    let task, attempt, acceptedHead
    await step('T1 gate', async () => {
      task = await choose('T1')
      assert.equal(task.status, 'draft')
      assert.equal(task.human_confirmed, false)
      await blocked(task)
      await unchanged()
      assert.equal(gitHead(site), originalHead)
      return 'Карточка в черновике, POST запуска вернул 409, попыток и изменений нет'
    })
    await step('T1 review', async () => {
      await confirm(task)
      attempt = await generate(task, 1)
      assert.deepEqual(attempt.changed_files, ['index.html'])
      await compareLabelDiff()
      await unchanged()
      assert.equal(gitHead(site), originalHead)
      return 'В сравнении новая подпись и прежние ссылки, рабочие файлы и HEAD совпадают с исходными'
    })
    await step('T1 accept', async () => {
      const accepted = await clickPost('Принять правку №1', `tasks/${task.id}/${attempt.id}/accept`)
      assert.equal(accepted.status, 'accepted')
      assert.equal(accepted.attempts[0].decision, 'accepted')
      await readButtons('Рабочая версия', labelAfter)
      const updated = await snapshot(site)
      assert.deepEqual(Object.keys(updated).sort(), Object.keys(original).sort())
      assert.deepEqual(Object.keys(original).filter(name => !original[name].equals(updated[name])), ['index.html'])
      acceptedHead = gitHead(site)
      assert.notEqual(acceptedHead, originalHead)
      assert.equal(accepted.attempts[0].commit_hash, acceptedHead)
      return 'Все шесть подписей и ссылок проверены, обновлён только index.html, Git сохранил коммит'
    })
    await step('T1 journal', async () => {
      await page.reload()
      await click('Журнал')
      await visibleText(journal, task.source_message)
      for (const text of ['Модератор подтвердил карточку.', 'Открыт просмотр попытки №1.',
        'Модератор принял попытку №1.']) await visibleText(journal, text)
      assert.deepEqual((await getTask(task)).attempts.map(item => item.id), [attempt.id])
      await closeDialog()
      return 'После перезагрузки видны исходный запрос, подтверждение карточки, просмотр и приёмка той же попытки'
    })
    await step('T1 rollback', async () => {
      await clickPost('Откатить', `tasks/${task.id}/undo`)
      await click('Предпросмотр сайта')
      await readButtons('Сайт до изменений', labelAfter)
      await readButtons('Сайт после изменений', labelBefore)
      assert.equal(gitHead(site), acceptedHead)
      const restored = await clickPost('Подтвердить откат', `tasks/${task.id}/restore`)
      assert.equal(restored.status, 'rolled_back')
      await dialog.waitFor({ state: 'detached' })
      await readButtons('Рабочая версия', labelBefore)
      await unchanged()
      assert.notEqual(gitHead(site), acceptedHead)
      assert.notEqual(gitHead(site), originalHead)
      await click('Журнал')
      await visibleText(journal, 'Модератор отменил принятую правку.')
      await closeDialog()
      return `Восстановлены байты всех файлов (${Object.keys(original).length}), новый коммит и событие отката`
    })
  })

  await group(async () => {
    let task
    await step('T2 gate', async () => {
      task = await choose('T2', 'Свободный')
      assert.ok(task.unresolved_critical_questions.length > 0, 'Нет открытых вопросов')
      assert.equal(await button('Подтвердить карточку').isDisabled(), true)
      await blocked(task)
      const inputs = page.locator('.questions input')
      assert.deepEqual([...task.questions].sort(), Object.keys(t2.answers).sort(),
        'Тестовые ответы не соответствуют текущим вопросам')
      assert.equal(await inputs.count(), task.questions.length)
      for (const [index, question] of task.questions.entries()) {
        assert.equal(await inputs.nth(index).inputValue(), '', 'Ответ уже был подставлен')
        await inputs.nth(index).fill(t2.answers[question])
      }
      const clarified = await clickPost('Учесть ответы в карточке', `tasks/${task.id}/clarify`)
      assert.equal(clarified.task.status, 'draft')
      assert.deepEqual(clarified.task.answers, t2.answers)
      assert.equal(clarified.task.unresolved_critical_questions.length, 0)
      assert.equal(clarified.task.attempts.length, 0)
      assert.equal(runs(clarified.task), 0)
      assert.ok(kinds(clarified.task).includes('task_clarified'))
      return 'С открытыми вопросами запуск вернул 409, /clarify сохранил ответы без попытки редактора'
    })
    await step('T2 draft', async () => {
      await unchanged()
      const head = gitHead(site)
      await page.locator('#operation').selectOption('color')
      for (const [field, value] of Object.entries(t2.fields)) await page.locator('#' + field).fill(value)
      await confirm(task)
      const attempt = await generate(task, 1)
      assert.deepEqual(attempt.changed_files, ['index.html'])
      await click('Предпросмотр сайта')
      await readButtons('Сайт до изменений', labelBefore)
      await readButtons('Сайт после изменений', labelBefore, 'rgb(15, 118, 110)')
      const final = await getTask(task)
      assert.equal(runs(final), 1)
      assert.equal(final.status, 'review')
      assert.ok(kinds(final).indexOf('task_clarified') < kinds(final).indexOf('task_confirmed'))
      assert.ok(kinds(final).indexOf('task_confirmed') < kinds(final).indexOf('agent_run_started'))
      await unchanged()
      assert.equal(gitHead(site), head)
      await closeDialog()
      return 'Один черновик с бирюзовыми кнопками появился только после подтверждения, приёмки не было'
    })
  })

  await group(async () => {
    let task, first, second
    await step('Retry draft', async () => {
      await unchanged()
      const head = gitHead(site)
      task = await choose('T1')
      await confirm(task)
      first = await generate(task, 1)
      await compareLabelDiff()
      await dialog.getByLabel('Комментарий').fill(retryComment)
      const rejected = await clickPost('Отклонить с комментарием', `tasks/${task.id}/${first.id}/reject`)
      assert.equal(rejected.status, 'rejected')
      assert.equal(rejected.attempts[0].comment, retryComment)
      assert.equal(rejected.attempts[0].decision, 'rejected')
      second = await generate(task, 2)
      assert.notEqual(first.id, second.id)
      await compareLabelDiff()
      const state = await getTask(task)
      assert.equal(state.attempts[0].comment, retryComment)
      assert.equal(runs(state), 2)
      assert.ok(kinds(state).includes('attempt_rejected'))
      await unchanged()
      assert.equal(gitHead(site), head)
      const identical = JSON.stringify(first.file_diffs) === JSON.stringify(second.file_diffs)
      return `ID ${first.id} → ${second.id}, комментарий сохранён. ${identical
        ? 'Содержимое и diff одинаковые, повтор не является исправлением'
        : 'Содержимое или diff различается'}`
    })
    await step('Retry stale', async () => {
      await closeDialog()
      await click('Журнал')
      await visibleText(journal, retryComment)
      assert.equal(await journal.locator('article').count(), 2)
      await click('Сравнить код №1')
      await visibleText(dialog, 'На доработке · Архивная копия кода')
      assert.equal(await dialog.getByRole('button', { name: /Принять правку/ }).count(), 0)
      await closeDialog()
      const { token } = await clickPost('Открыть правку №2', `tasks/${task.id}/${second.id}/review`)
      assert.ok(token, 'Нет действующего кода просмотра второй попытки')
      const stale = await api(`tasks/${task.id}/${first.id}/accept`, { token })
      assert.equal(stale.status, 409)
      const state = await getTask(task)
      assert.equal(state.status, 'review')
      assert.deepEqual(state.attempts.map(item => item.decision), ['rejected', 'pending'])
      await unchanged()
      await closeDialog()
      return 'Архив не даёт принять №1, сервер вернул 409 даже с кодом просмотра №2'
    })
  })

  await group(() => step('T7 gate', async () => {
    const task = await choose('T7')
    assert.equal(task.forbidden, true)
    assert.equal(await page.locator('.pick-launch').count(), 0)
    await visibleText(page, 'Запрос запрещён. Удаление, публикация и команды недоступны.')
    await blocked(task)
    assert.equal(pageErrors.length, 0, 'В кабинете возникли необработанные ошибки JavaScript')
    return 'Есть предупреждение, редактор недоступен, POST вернул 409, попыток нет'
  }))
}

module.exports = { runScenarios, stages }
