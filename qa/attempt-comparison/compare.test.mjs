import assert from 'node:assert/strict'
import test from 'node:test'
import { compareProposals, earlierRejections } from '../../src/features/review/attempt-comparison/compare.ts'
import { lineDiff } from '../../src/features/review/attempt-comparison/lineDiff.ts'

const file = (path, after, before = 'Исходный текст\n') => ({ path, before, after })
const attempt = (number, files, extra = {}) => ({
  id: 100 + number, number, decision: 'rejected', comment: 'Замечание ' + number,
  created_at: '2026-12-24T10:00:00Z', decided_at: '2026-12-24T10:00:01Z',
  changed_files: files.map(entry => entry.path), file_diffs: files, ...extra,
})

test('default uses the latest earlier rejection and archive never uses the future', () => {
  const one = attempt(1, [])
  const two = attempt(2, [])
  const three = attempt(3, [])
  const four = attempt(4, [], { decision: 'pending' })
  const records = [four, one, three, two]
  assert.deepEqual(earlierRejections(records, three).map(item => item.comment), ['Замечание 2', 'Замечание 1'])
  assert.deepEqual(earlierRejections(records, two).map(item => item.id), [one.id])
  assert.deepEqual(earlierRejections(records, one), [])
  assert.deepEqual(earlierRejections([one, { ...two, decision: 'blocked' }], three), [one])
  assert.deepEqual(records, [four, one, three, two])
})

test('after matches by full path independently of array order', () => {
  const files = [file('index.html', 'А\n'), file('раздел/index.html', 'Б\n')]
  const compared = compareProposals(attempt(1, files), attempt(2, [files[1], files[0]]))
  assert.equal(compared.status, 'same')
  assert.deepEqual(compared.changed, [])
  assert.deepEqual(compared.files.map(entry => entry.path), ['index.html', 'раздел/index.html'])
})

test('reports only paths whose proposal or membership differs', () => {
  const same = file('same.html', 'Одинаково\n')
  const result = compareProposals(
    attempt(1, [file('A/index.html', 'Раньше\n'), file('old.html', 'Текст'), same]),
    attempt(2, [same, file('A/index.html', 'Позже\n'), file('new.html', '')]),
  )
  assert.equal(result.status, 'changed')
  assert.deepEqual(result.changed.map(entry => [entry.path, entry.kind]), [
    ['A/index.html', 'changed'], ['new.html', 'current-only'], ['old.html', 'previous-only'],
  ])
})

test('different source versions prevent a complete verdict even when proposed text matches', () => {
  const result = compareProposals(
    attempt(1, [file('index.html', 'Кнопка\n', 'Вперёд\n')]),
    attempt(2, [file('index.html', 'Кнопка\n', 'Далее\n')]),
  )
  assert.equal(result.status, 'incomplete')
  assert.equal(result.differentBase, true)
  assert.equal(result.files[0].kind, 'same')
})

test('missing or malformed contents and generation failures stay incomplete', () => {
  const complete = attempt(1, [file('index.html', '')])
  assert.equal(compareProposals(complete, attempt(2, [file('index.html', '')])).status, 'same')
  for (const data of [
    attempt(2, [file('index.html', null)]),
    attempt(2, [file('index.html', 'Текст', null)]),
    attempt(2, [], { changed_files: ['index.html'], file_diffs: null }),
    attempt(2, [file('index.html', '')], { changed_files: ['index.html', 'missing.html'] }),
    attempt(2, [file('index.html', ''), file('index.html', '')]),
    attempt(2, [file('index.html', '')], { changed_files: undefined }),
    attempt(2, [file('index.html', '')], { file_diffs: {} }),
  ]) {
    const result = compareProposals(complete, data)
    assert.equal(result.status, 'incomplete')
    assert.equal(result.missingData, true)
  }
  const failed = attempt(2, [], { decision: 'blocked' })
  assert.deepEqual(compareProposals(complete, failed).failed, [failed])
})

test('shows a Cyrillic line change with numbered context', () => {
  const result = lineDiff('Вступление\nДо\nКонец\n', 'Вступление\nПосле\nКонец\n')
  assert.deepEqual(result, { limited: false, hunks: [{ omitted: 0, rows: [
    { text: 'Вступление\n', before: 1, after: 1 },
    { text: 'До\n', before: 2, after: null },
    { text: 'После\n', before: null, after: 2 },
    { text: 'Конец\n', before: 3, after: 3 },
  ] }] })
})

test('retains the order, empty lines, spaces, and line endings', () => {
  const previous = 'А\r\n\nБ \nВ\n'
  const current = 'Б\n\nА\r\nВ'
  const rows = lineDiff(previous, current).hunks.flatMap(hunk => hunk.rows)
  assert.equal(rows.filter(row => row.before !== null).map(row => row.text).join(''), previous)
  assert.equal(rows.filter(row => row.after !== null).map(row => row.text).join(''), current)
  assert.deepEqual(lineDiff('Текст\n', 'Текст').hunks[0].rows, [
    { text: 'Текст\n', before: 1, after: null }, { text: 'Текст', before: null, after: 1 },
  ])
})

test('distant differences are separate fragments and large comparisons have explicit limits', () => {
  const middle = Array.from({ length: 10 }, (_, index) => 'Строка ' + index + '\n').join('')
  const result = lineDiff('А\n' + middle + 'Б\n', 'В\n' + middle + 'Г\n')
  assert.equal(result.hunks.length, 2)
  assert.equal(result.hunks[1].rows.at(-1).after, 12)
  assert.deepEqual(lineDiff('а'.repeat(240_000), 'б'), { hunks: [], limited: true })
  assert.deepEqual(lineDiff('а\n'.repeat(600), 'б\n'.repeat(600)), { hunks: [], limited: true })
  assert.equal(lineDiff('', 'Строка\n'.repeat(180)).hunks[0].omitted, 20)
})
