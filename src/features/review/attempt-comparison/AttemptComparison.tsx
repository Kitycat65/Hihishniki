import { useMemo, useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { time } from '../../../shared/api'
import { compareProposals, earlierRejections, type ComparedFile, type SavedAttempt } from './compare'
import { lineDiff } from './lineDiff'
import './attempt-comparison.css'

function dateLabel(value: string) {
  return value && Number.isFinite(Date.parse(value)) ? time(value) : 'дата недоступна'
}

function FileDifference({file, previousNumber, currentNumber}: {
  file: ComparedFile; previousNumber: number; currentNumber: number
}) {
  const [index, setIndex] = useState(0)
  const { previous, current } = file
  const difference = useMemo(() => previous !== undefined && current !== undefined
    ? lineDiff(previous, current) : undefined, [previous, current])
  const hunk = difference?.hunks[index]
  return <>
    {file.base === 'different' && <p>Исходный текст этого файла различается. Разница показывает, чем отличаются предложения.</p>}
    {file.base === 'missing' && <p>Для этого файла нет исходного текста одной из попыток.</p>}
    {file.kind === 'previous-only' && <p>Файл есть только в списке затронутых файлов попытки №{previousNumber}.</p>}
    {file.kind === 'current-only' && <p>Файл есть только в списке затронутых файлов попытки №{currentNumber}.</p>}
    {file.kind === 'missing' && <p>Предложенный текст файла доступен не для обеих попыток.</p>}
    {file.kind === 'same' && <p>Предложенный текст совпадает.</p>}
    {file.kind === 'changed' && difference?.limited && <p>{hunk
      ? 'Показаны первые фрагменты разницы.'
      : 'Построчная разница скрыта из-за размера файла. Предложенный текст различается.'}</p>}
    {hunk && difference && <>
      <div className="attempt-change-navigation">
        <button type="button" className="header-button" disabled={index === 0} onClick={() => setIndex(index - 1)}>
          <ChevronLeft aria-hidden="true"/>Предыдущий фрагмент
        </button>
        <span role="status">Фрагмент {index + 1} из {difference.hunks.length}</span>
        <button type="button" className="header-button" disabled={index + 1 === difference.hunks.length}
          onClick={() => setIndex(index + 1)}><ChevronRight aria-hidden="true"/>Следующий фрагмент</button>
      </div>
      <p className="attempt-change-meta">Номера строк · №{previousNumber} / №{currentNumber}</p>
      <div className="attempt-change-lines">
        {hunk.rows.map(({ text, before, after }) => {
          const ending = text.endsWith('\r\n') ? 'CRLF' : text.endsWith('\n') ? 'LF' : 'без переноса'
          const content = text.replace(/\r?\n$/, '')
          const shortened = content.length > 800
          const marker = before === null ? '+' : after === null ? '−' : ''
          return <div key={`${before}:${after}`} className={marker === '+' ? 'added' : marker === '−' ? 'removed' : ''}>
            <span>{before}</span><span>{after}</span><span aria-hidden="true">{marker}</span>
            <code>{shortened ? content.slice(0, 800) : content}
              {shortened && <small> … строка сокращена</small>}
              {marker && <small>{ending}</small>}
            </code>
          </div>
        })}
      </div>
      {hunk.omitted > 0 && <p>Строк скрыто в этом фрагменте · {hunk.omitted}</p>}
    </>}
  </>
}

function ProposalDifference({previous, current}: {previous: SavedAttempt; current: SavedAttempt}) {
  const comparison = useMemo(() => compareProposals(previous, current), [previous, current])
  const interesting = comparison.files.filter(file => file.kind !== 'same' || file.base !== 'same')
  const [selectedPath, setSelectedPath] = useState('')
  const file = interesting.find(item => item.path === selectedPath) ?? interesting[0]
  const status = comparison.status === 'same' ? `Результат совпадает с попыткой №${previous.number}`
    : comparison.status === 'changed' ? 'Есть изменения' : 'Сравнение неполное'

  return <>
    <div role="status" className="attempt-change-status" data-status={comparison.status}>
      <strong>{status}</strong>
      {comparison.status === 'same' && <p>Перед приёмкой проверьте замечание. Сохранённые предложения одинаковы.</p>}
      {comparison.status === 'changed' && <p>Сверьте изменения с замечанием перед приёмкой.</p>}
      {comparison.differentBase && <p>Исходные версии некоторых файлов различаются. Это может объяснять часть изменений.</p>}
      {comparison.missingData && <p>Часть данных о файлах или их содержимом отсутствует.</p>}
      {comparison.failed.map(attempt => <p key={attempt.id}>Попытка №{attempt.number} завершилась без готового предложения.</p>)}
    </div>
    <p className="attempt-change-meta">
      №{previous.number} · замечание от {dateLabel(previous.decided_at ?? previous.created_at)}
      {' → '}№{current.number} · предложение от {dateLabel(current.created_at)}
    </p>
    <blockquote tabIndex={0}>{previous.comment?.trim() ? previous.comment : 'Комментарий не сохранился.'}</blockquote>
    {comparison.changed.length > 0 && <p className="attempt-change-paths">
      <strong>Различия в файлах · {comparison.changed.length}</strong>
      {' · '}{comparison.changed.slice(0, 3).map(item => item.path).join(', ')}
      {comparison.changed.length > 3 && ` · ещё ${comparison.changed.length - 3}`}
    </p>}
    {file && <details className="attempt-change-details">
      <summary>Разница между попытками</summary>
      <label>Файл между попытками
        <select value={file.path} onChange={event => setSelectedPath(event.target.value)}>
          {interesting.map(item => <option key={item.path} value={item.path}>{item.path}</option>)}
        </select>
      </label>
      <FileDifference key={file.path} file={file} previousNumber={previous.number} currentNumber={current.number}/>
    </details>}
    <p className="attempt-change-meta">Сравнение охватывает сохранённые предложения по затронутым файлам.</p>
  </>
}

export default function AttemptComparison({attempts, current}: {
  attempts: readonly SavedAttempt[]; current: SavedAttempt
}) {
  const candidates = earlierRejections(attempts, current)
  const [previousId, setPreviousId] = useState<number>()
  const previous = candidates.find(attempt => attempt.id === previousId) ?? candidates[0]
  if (!previous) return null

  return <details className="attempt-comparison">
    <summary>Что изменилось после замечания</summary>
    <div className="attempt-comparison-body">
      {candidates.length > 1 && <label>Сравнить с отклонённой попыткой
        <select value={previous.id} onChange={event => setPreviousId(Number(event.target.value))}>
          {candidates.map(attempt => <option key={attempt.id} value={attempt.id}>
            №{attempt.number} · {dateLabel(attempt.decided_at ?? attempt.created_at)}
          </option>)}
        </select>
      </label>}
      <ProposalDifference key={previous.id} previous={previous} current={current}/>
    </div>
  </details>
}
