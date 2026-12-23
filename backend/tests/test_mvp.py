"""Integration with isolated SQLite and Git. No network model or user data."""
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from agent.editors import TestEditor

class Flow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import sys
        # Configuration and the SQLAlchemy engine are bound at import time.
        # Isolate our app modules so other suites can use their own temporary DB.
        def detach_app():
            names = [name for name in sys.modules if name == "app" or name.startswith("app.")]
            return {name: sys.modules.pop(name) for name in names}

        previous = detach_app()
        cls.addClassCleanup(sys.modules.update, previous)
        cls.addClassCleanup(detach_app)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.env = patch.dict(os.environ, STORAGE_DIR=cls.tmp.name, CASE_ZIP_PATH=cls.tmp.name+"/missing")
        cls.env.start()
        cls.addClassCleanup(cls.env.stop)
        from app.database import engine
        cls.addClassCleanup(engine.dispose)
        from app.moderator import create_app
        cls.editor = TestEditor()
        cls.client=TestClient(create_app(cls.editor, "testing"),base_url="http://127.0.0.1:8765",
                              headers={"x-mvp":"testing"})
        cls.client.__enter__()
        cls.addClassCleanup(cls.client.__exit__, None,None,None)

    def send(self,url,data=None,code=200):
        r=self.client.post('/api/tasks'+url,json=data)
        self.assertEqual(r.status_code,code,r.text[:350])
        return r.json()

    def create(self,text='В каталоге на всех карточках вместо «Далее» напишите «Перейти».'):
        task=self.send("",{"text":text})
        self.path='/'+str(task['id'])
        fields=('title','page','change','expected_result','acceptance_checks','answers','before','after','operation')
        return {key:task[key] for key in fields}

    def test_control(self):
        for headers in [{"x-mvp":"wrong"},{"origin":"https://example.org"},{"host":"example.org"}]:
            self.assertEqual(self.client.get("/api/home", headers=headers).status_code,403)
        self.assertEqual(self.client.post("/api/projects/open-city/reset").status_code,404)
        for text in ['Сделайте кнопку заметнее', 'В форме слишком много полей', 'Хочу быстрее', 'Удалите старые страницы']:
            card=self.create(text)
            self.send(self.path+'/confirm',card,409)
            self.send(self.path+'/run',code=409)

    def test_full_chain(self):
        card=self.create()
        p=self.path
        self.send(p+'/run',code=409)
        self.send(p+'/confirm',{**card,"acceptance_checks":[" "]},422)
        self.send(p+'/confirm',card)
        t=self.send(p+'/run')
        self.assertEqual(t["status"],"review")
        a=t['attempts'][-1]
        q=p+'/'+str(a['id'])
        self.send(q+'/accept',{"token":"x"},409)
        self.send(q+'/review')
        self.send(q+'/reject',{"comment":"Сохранить ссылки"})
        with patch.object(self.editor,"propose", wraps=self.editor.propose) as propose:
            t=self.send(p+'/run')
            self.assertEqual(propose.call_args.args[2],"Сохранить ссылки")
            self.assertEqual(list(propose.call_args.args[1]),["index.html"])
        self.send(q+'/review',code=409)
        q=p+'/'+str(t['attempts'][-1]['id'])
        old=self.send(q+'/review')['token']
        token=self.send(q+'/review')['token']
        self.send(q+'/accept',{"token":old},409)
        url=self.client.get('/api/home').json()['preview']+t['live_preview_url']
        initial=self.client.get(url).content
        self.assertIn("Далее".encode(),initial)
        self.assertEqual(self.send(q+'/accept',{"token":token})["status"],"accepted")
        self.assertIn("Перейти".encode(),self.client.get(url).content)
        undo=self.send(p+'/undo')
        self.send(p+'/restore',{'stage_id':'fake'},409)
        self.assertEqual(self.send(p+'/restore',{'stage_id':undo['stage_id']})['status'],'rolled_back')
        self.assertEqual(self.client.get(url).content,initial)
        saved = self.client.get('/api/tasks'+p).json()
        self.assertIn('Перейти', saved['source_message'])
        self.assertEqual([x['decision'] for x in saved['attempts']], ['rejected','accepted'])
        self.assertEqual(saved['attempts'][0]['comment'], 'Сохранить ссылки')
        self.assertEqual([x['version'] for x in saved['attempts']], [1,1])
        self.assertTrue(all(x['started_at'] <= x['decided_at'] for x in saved['attempts']))
        self.assertTrue(all(e['at'].endswith(('Z','+00:00')) for e in saved['journal']))
        self.assertEqual([e['kind'] for e in saved['journal'] if e['kind'] in (
            'task_confirmed', 'review', 'attempt_rejected', 'attempt_accepted', 'task_rolled_back'
        )], ['task_confirmed','review','attempt_rejected','review','review','attempt_accepted','task_rolled_back'])
        self.assertNotIn(token, str(saved))

    def test_versions_and_saved_answers(self):
        card=self.create("Сделайте кнопку заметнее.")
        q=self.client.get('/api/tasks'+self.path).json()['questions']
        card.update(answers={q[0]:"Каталог"}, title="Выделить кнопку")
        self.send(self.path+'/save',card)
        saved=self.client.get('/api/tasks'+self.path).json()
        self.assertEqual(saved['answers'],card['answers'])
        self.assertEqual(saved['unresolved_critical_questions'],q[1:])
        self.assertEqual(saved['versions'][0]['confirmed'],False)
        self.send(self.path+'/run',code=409)
        card.update(answers=dict(zip(q,["Каталог","Далее","Оранжевый фон"])), before="Далее",
                    after="#EA5200", operation="color", page="Каталог", change="Фон кнопок",
                    expected_result="Оранжевый фон", acceptance_checks=["Ссылки сохранены"])
        self.send(self.path+'/confirm',card)
        task=self.send(self.path+'/run')
        self.assertEqual(task['attempts'][0]['version'],2)
        self.assertEqual(task['versions'][1]['card']['answers'],card['answers'])
        self.assertEqual(len(task['versions'][0]['card']['answers']),1)

    def test_typo_only_in_selected_lesson(self):
        card=self.create("В описании занятия «Основы Python» опечатка: «програмирование». Исправьте, пожалуйста.")
        self.assertEqual(card['operation'],'typo')
        self.send(self.path+'/confirm',card)
        with patch.object(self.editor,'propose',wraps=self.editor.propose) as propose:
            t=self.send(self.path+'/run')
            self.assertEqual(list(propose.call_args.args[1]),['catalog.js'])
        self.assertEqual(t['lesson_id'],1)
        file,=t['attempts'][0]['file_diffs']
        self.assertEqual(file['after'],file['before'].replace('програмирования','программирования'))
        self.assertIn('Основы Python',file['after'])

    def test_declined_without_agent(self):
        self.create("Удалите страницы")
        t=self.send(self.path+'/decline',{'reason':'Удаление запрещено'})
        self.assertEqual(t['journal'][-1]['kind'],'task_declined')
        self.assertEqual(t['attempts'],[])
        self.send(self.path+'/run',code=409)

    def test_strict_filter_and_footer_scope(self):
        card=self.create("В каталоге добавьте фильтр «Бесплатно». Оставить занятия с нулевой ценой.")
        self.assertEqual(card['operation'],'filter')
        self.send(self.path+'/confirm',card)
        with patch.object(self.editor,'propose',return_value={"field":"id","equals":"0","label":"Бесплатно"}):
            self.send(self.path+'/run',code=422)
        t=self.send(self.path+'/run')
        self.assertEqual([x['decision'] for x in t['attempts']],['blocked','pending'])
        changes,=t['attempts'][-1]['file_diffs']
        self.assertIn('lesson.price !== 0',changes['after'])
        self.assertEqual(sum(a is None for a,b in changes['rows']),changes['lines_added'])
        card=self.create("Внизу на всех страницах стоит 2019 год, поменяйте на 2026.")
        self.assertEqual(card['operation'],'year')
        self.send(self.path+'/confirm',card)
        with patch.object(self.editor,'propose',return_value={'index.html':'<footer>2026</footer>'}):
            self.send(self.path+'/run',code=422)
        year=self.send(self.path+'/run')
        self.assertEqual(len(year['attempts'][-1]['file_diffs']),4)
        for file in year['attempts'][-1]['file_diffs']:
            self.assertEqual(file['after'],file['before'].replace('<footer>© 2019','<footer>© 2026'))

    def test_stale_review_after_accept_and_undo(self):
        card=self.create()
        self.send(self.path+'/confirm',card)
        pending=self.send(self.path+'/run')['attempts'][0]
        old=self.path+'/'+str(pending['id'])
        token=self.send(old+'/review')['token']
        card=self.create()
        self.send(self.path+'/confirm',card)
        other=self.send(self.path+'/run')['attempts'][0]
        current=self.path+'/'+str(other['id'])
        self.send(current+'/accept',{'token':self.send(current+'/review')['token']})
        self.send(old+'/accept',{'token':token},409)
        undo=self.send(self.path+'/undo')
        self.send(self.path+'/restore',{'stage_id':undo['stage_id']})
        self.send(old+'/review',code=409)
        self.assertEqual(self.send(old+'/reject',{'comment':'Обновить версию сайта'})['status'],'rejected')

    def test_extra_edit(self):
        card=self.create()
        self.send(self.path+'/confirm',card)
        with patch.object(self.editor,'propose',return_value={'index.html':'unexpected'}):
            self.send(self.path+'/run',code=422)
        t=self.client.get('/api/tasks'+self.path).json()
        self.assertEqual(t['attempts'][-1]['decision'],'blocked')
        self.assertEqual(t['status'],'confirmed')
        self.assertEqual(self.send(self.path+'/run')['attempts'][-1]['number'],2)

    def test_clarify(self):
        card=self.create("Сделайте кнопку заметнее.")
        questions=self.client.get("/api/tasks"+self.path).json()['questions']
        card.update(answers=dict(zip(questions,["Каталог","Далее","Оранжевый фон #DA5500"])),
                    before="Далее",after="#DA5500",page="Каталог",operation="color",title="Цвет кнопки",
                    expected_result="Фон #DA5500",acceptance_checks=["Адрес тот же"],change="Изменить фон")
        self.send(self.path+'/confirm',{**card,'after':'red; background:url(x)'},422)
        self.send(self.path+'/confirm',card)
        self.assertIn("#DA5500",self.send(self.path+'/run')['attempts'][-1]['diff'])

    def test_reconfirm(self):
        card=self.create()
        p=self.path
        self.send(p+'/confirm',card)
        t=self.send(p+'/edit')
        self.assertFalse(t['human_confirmed'])
        self.send(p+'/run',code=409)
        t=self.send(p+'/confirm',{**card,'after':'Подробнее','expected_result':'Новая подпись Подробнее',
                           'change':'Заменить Далее на Подробнее','acceptance_checks':['Новая подпись Подробнее']})
        self.assertTrue(t['human_confirmed'])
        self.assertIn('Подробнее',self.send(p+'/run')['attempts'][0]['diff'])

    def test_tampered(self):
        from app.services.agent_bridge import sandbox
        card=self.create()
        p=self.path
        self.send(p+'/confirm',card)
        a=self.send(p+'/run')['attempts'][-1]
        q=p+'/'+str(a['id'])
        key=self.send(q+'/review')['token']
        stage=sandbox._stage(a['stage_id'])/'site'/'index.html'
        stage.write_text(stage.read_text().replace('lesson.html?id=', 'about.html?id='))
        self.send(q+'/accept',{'token':key},409)
        self.assertEqual(self.client.get('/api/tasks'+p).json()['status'],'review')
