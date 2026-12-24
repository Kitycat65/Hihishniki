import { Clock, MessagesSquare, FileCheck2, History } from 'lucide-react'
import { names, time, type Card, type Task, type Attempt } from './api'

export function CardSummary({card}:{card:Card}) {
  const values = [
    ['Название',card.title], ['Страница',card.page], ['Файлы',card.files.join(', ')],
    ...(card.scope_change ? [['Уточнение','Модератор выбрал другую правку']] : []),
    ...(card.anchor ? [['Выбор на сайте',card.anchor.label]] : []),
    ['Задание',card.change], [card.visual?.effect==='block'?'Место и новый блок':card.visual?.effect==='image'?'Место и изображение':card.visual?.effect==='move'?'Элемент и новое место':card.visual?.effect==='content'?'Элемент и новый текст':card.visual?'Элемент и цвет':card.operation==='color'?'Кнопка и фон':'Было → Стало',
      card.before || card.after ? (card.before || '…')+' → '+(card.after || '…') : ''],
    ['Результат',card.expected_result], ['Проверка',card.acceptance_checks.join('\n')],
    ...card.questions.map(q=>[card.question_labels?.[q] || q,card.answers[q] || 'Ожидает ответа'])
  ]
  return <dl className="card-summary">{values.map(([k,v])=>
    <div key={k}><dt>{k}</dt><dd>{v || 'Не заполнено'}</dd></div>)}</dl>
}

export default function Journal({task,compare,openTask}:{task:Task; compare:(attempt:Attempt)=>void; openTask?:(id:number)=>void}) {
  return <div className="journal">
    <div className="journal-left">
      <section>
        <h2><MessagesSquare/>Исходное сообщение {task.source_message_id}</h2>
        <time>{time(task.created_at)}</time>
        <p>{task.source_message}</p>
      </section>
      <section>
        <h2><FileCheck2/>Карточка задачи <span className={'state '+task.status}>{names[task.status]}</span></h2>
        <CardSummary card={task}/>
        {task.versions.length>0 && <div className="versions">
          {task.versions.map((v,i)=><details key={i}>
            <summary>№{i+1} · {v.confirmed?'Подтверждена':'Черновик'} · {time(v.at)}</summary>
            <CardSummary card={v.card}/>
          </details>)}
        </div>}
      </section>
    </div>
    <div className="journal-right">
      <section>
        <h2><History/>Попытки агента <small>{task.attempts.length}</small></h2>
        {!task.attempts.length && <p>Пока нет попыток.</p>}
        {task.attempts.map(a=><article key={a.id}>
          <div className="row-between">
            <strong>Попытка №{a.number}</strong>
            <span className={'state '+a.decision}>{names[a.decision] || a.decision}</span>
          </div>
          <div className="meta">{names[a.mode] || a.mode}{a.version ? ' · Карточка №'+a.version : ''}</div>
          <time>Запуск · {time(a.started_at)}</time>
          <p>{a.summary}</p>
          {a.comment && <blockquote>{a.comment}</blockquote>}
          <div className="row-between">
            <time>{a.decided_at && (a.decision==='blocked'?'Остановка':'Решение')+' · '+time(a.decided_at)}</time>
            {a.file_diffs.length>0 && <button className="header-button" onClick={()=>compare(a)}>Сравнить код №{a.number}</button>}
          </div>
        </article>)}
      </section>
      <section>
        <h2><Clock/>История событий</h2>
        <small>Часовой пояс · {Intl.DateTimeFormat().resolvedOptions().timeZone}</small>
        <ol>{task.journal.slice().reverse().map(e=><li key={e.id}>
          <time>{time(e.at)}</time><span>{e.text}</span>
          {e.linked_task_id && openTask && (
            <button type="button" className="quiet" onClick={()=>openTask(e.linked_task_id!)}>
              Открыть заявку №{e.linked_task_id}
            </button>
          )}
        </li>)}</ol>
      </section>
    </div>
  </div>
}
