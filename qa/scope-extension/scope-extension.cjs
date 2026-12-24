// Браузерный сценарий проверки согласования расширения объёма правки с перезагрузкой.
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const { execFileSync } = require('node:child_process')
const run = require('../windows/harness.cjs')

function buildThreePageZip(python, zipPath) {
  execFileSync(python, [
    '-c',
    `import zipfile, sys
with zipfile.ZipFile(sys.argv[1], 'w') as zf:
    zf.writestr('index.html', "<!doctype html><html><head><title>Главная</title></head><body><nav><a href='second.html'>Программа</a></nav><h1>Музей</h1></body></html>")
    zf.writestr('second.html', "<!doctype html><html><head><title>Вторая</title></head><body><nav><a href='index.html'>Программа</a></nav><p>Зал</p></body></html>")
    zf.writestr('third.html', "<!doctype html><html><head><title>Третья</title></head><body><nav><a href='index.html'>Программа</a></nav><p>Архив</p></body></html>")
`,
    zipPath,
  ])
}

run(async ({ python, temp, page, frame, transfer, click }) => {
  const zipPath = path.join(temp, 'ThreePages.zip')
  buildThreePageZip(python, zipPath)

  // 1. Загружаем 3-страничный сайт
  await page.locator('.upload-site-button input[type="file"]').setInputFiles(zipPath)
  await page.locator('.project-bar').getByText('ThreePages', { exact: false }).waitFor()
  console.log('OK uploaded 3-page site')

  // 2. Создаём задачу и выбираем замену «Программа» -> «Маршрут» на одной странице index.html
  await page.getByLabel('Исходное сообщение').fill('Замените «Программа» на «Маршрут» на главной странице.')
  await page.getByRole('button', { name: 'Создать карточку' }).click()
  await page.locator('.questions input').first().waitFor()
  const qInputs = page.locator('.questions input')
  const count = await qInputs.count()
  for (let i = 0; i < count; i++) {
    await qInputs.nth(i).fill('Уточнено заказчиком')
  }

  await page.getByRole('button', { name: /Выбрать на сайте/ }).click()
  await page.getByRole('button', { name: 'Текст страницы', exact: true }).click()
  await frame.getByRole('link', { name: 'Программа' }).click()
  await page.getByLabel('Новый текст').fill('Маршрут')
  await transfer()
  await click('Подтвердить карточку')
  await page.getByRole('button', { name: 'Расширить объём правки' }).waitFor()
  console.log('OK single-page task confirmed')

  // 3. Запрашиваем расширение на second.html -> проверяем сохранение после перезагрузки!
  await click('Расширить объём правки')
  await page.locator('.scope-ext-item input[type="checkbox"]').first().waitFor()
  // По умолчанию чекбоксы не отмечены
  const checkedCount = await page.locator('.scope-ext-item input[type="checkbox"]:checked').count()
  assert.equal(checkedCount, 0, 'Дополнительные места не должны быть выбраны по умолчанию')
  await page.locator('.scope-ext-item', { hasText: 'second.html' }).locator('input[type="checkbox"]').check()
  await page.locator('.scope-ext-field textarea').fill('Заказчик попросил обновить вторую страницу')
  await click('Запросить расширение')
  await page.getByText('Запуск заблокирован до решения').waitFor()
  assert.equal(await page.getByRole('button', { name: 'Выполнить тест' }).isDisabled(), true)

  // Перезагрузка страницы: открытый запрос и блокировка сохраняются
  await page.reload()
  await page.getByText('Запуск заблокирован до решения').waitFor()
  assert.equal(await page.getByRole('button', { name: 'Выполнить тест' }).isDisabled(), true)
  console.log('OK pending extension persisted after reload')

  // 4. Отменяем расширение -> проверяем, что возвращается исходное состояние
  await click('Отменить расширение')
  await page.getByRole('button', { name: 'Расширить объём правки' }).waitFor()
  assert.equal(await page.getByRole('button', { name: 'Выполнить тест' }).isDisabled(), false)
  console.log('OK extension cancelled cleanly')

  // 5. Повторяем запрос и разрешаем расширение -> новое подтверждение -> запуск -> приёмка -> откат
  await click('Расширить объём правки')
  await page.locator('.scope-ext-item', { hasText: 'second.html' }).locator('input[type="checkbox"]').check()
  await page.locator('.scope-ext-field textarea').fill('Согласовали расширение на вторую страницу')
  await click('Запросить расширение')
  await click('Разрешить расширение')

  // После разрешения требуется новое явное подтверждение карточки
  await page.getByLabel('Разрешаю замену во всех перечисленных местах').check()
  await click('Подтвердить карточку')
  await click('Выполнить тест')
  await page.locator('.file-check').waitFor()
  const acceptBtn = page.getByRole('button', { name: /Принять правку №/ })
  assert.equal(await acceptBtn.isDisabled(), true, 'Приёмка должна быть заблокирована до просмотра всех файлов')
  const fileTabs = page.locator('.result-files button')
  const tabCount = await fileTabs.count()
  assert.equal(tabCount, 2, 'Должны быть показаны 2 изменённых файла')
  for (let i = 0; i < tabCount; i++) {
    await fileTabs.nth(i).click()
    await page.locator('.file-check input[type="checkbox"]').check()
  }
  await acceptBtn.click()
  await page.getByText('Правка принята').waitFor()
  console.log('OK extended task accepted on 2 pages')

  // Откат
  await page.getByRole('button', { name: 'Откатить' }).click()
  await page.locator('dialog').waitFor()
  await click('Подтвердить откат')
  await page.getByText('Правка отменена').waitFor()
  console.log('OK extended task rolled back cleanly')

  // Проверка узкого экрана 375px
  await page.setViewportSize({ width: 375, height: 812 })
  await page.getByRole('button', { name: 'Журнал' }).click()
  await page.locator('dialog').waitFor()
  await page.getByText('Запрошено расширение объёма правки').first().waitFor()
  console.log('OK journal verified at 375px')
})
