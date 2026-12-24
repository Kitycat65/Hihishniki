"""30 real, short Qwen proposals. Use only generated data and a temporary sandbox."""
import os
from pathlib import Path
from statistics import median
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from agent.editors import Ollama

# The choices and texts below simulate human approval, not automatic planning.
SAMPLES = {
    "content": [
        "Ближайший сеанс в 18:30", "Выбрать мастерскую", "Практикум «Свет & тень»",
        "Записаться на 2 марта", "Москва → Казань", "Привезём за 3–5 дней",
    ],
    "note": [
        "Экспозиция\nВ зале идёт монтаж\n* Открытие в пятницу",
        "Пересадка\nПлатформа № 4\nВыход к реке",
        "Практика\nПриходите без записи", "Контакты\nПишите в чат клуба",
    ],
    "faq": [
        "Посылки\nГде получать? | На стойке № 3",
        "Велопрокат\nЕсть шлемы? | Да\nНужен залог? | Нет",
        "Турнир\nМожно с семьёй? | Да, вход свободный",
        "Доступность\nГде пандус? | Со стороны сада",
    ],
    "list": [
        "В дорогу\nВода\nДождевик\n* Фонарь",
        "Перед уроком\nОткройте тетрадь\nЗапишите дату",
        "Ингредиенты\nЯблоко\nМёд\nКорица", "Подача заявки\nРезюме\nПортфолио",
    ],
    "cards": [
        "Абонементы\nДень | До 16:00\nВечер | После 16:00",
        "Прогулки\nБерег | Утром\nЛес | Днём",
        "Секции\nРоботы | 8+\nШахматы | 6+",
        "Клубы\nРепетиции | По вторникам\nКино | В четверг",
    ],
    "table": [
        "Тарифы\nЧас | 350 ₽\n* День | 900 ₽", "Ростовка\nS | 44\nM | 46",
        "Лекторий\nСб | 11:00–13:00\nВс | 12:00–16:00",
        "Заселение\nЗаезд | 14:00\nВыезд | 11:30",
    ],
    "background": ["#5E3B1A", "#BF3221"],
    "text": ["#4433CC", "#112233"],
}


def main():
    from app.services.checked import check_card, materialize, propose_with_retry
    from app.services.git_sandbox import snapshot_hash
    from app.services.visual import targets
    model = Ollama()
    model.attempt_limit = 3
    elapsed = []
    hits = 0
    for layout, texts in SAMPLES.items():
        for value in texts:
            i = len(elapsed)
            name = ("index.html", "pages/обзор дня.html", "Афиша/май.htm")[i % 3]
            source = {name: "<html><head></head><body><h1>Площадка</h1><p>Описание</p></body></html>"}
            target = targets(source, name)[0]
            is_block = layout in ("table","cards","list","faq","note")
            choice = dict(revision=snapshot_hash(source), target=target["id"],
                          effect="block" if is_block else layout)
            if is_block:
                choice["layout"] = layout
            change = "Под заголовком нужен блок" if is_block else ("Поменять заголовок" if layout=="content" else "Изменить цвет")
            card = dict(source_message=change+" на странице "+name, visual=choice, operation="visual",
                        status="confirmed",human_confirmed=True, page=name,files=[name],title=change,
                        change=change,questions=[],answers={},unresolved_critical_questions=[],
                        expected_result=value,acceptance_checks=["Сохранить остальную страницу"],
                        before="Заголовок · Площадка", after=value)
            expected = check_card(card,source)
            start = time.monotonic()
            try:
                reply = propose_with_retry(model,card,source,"")
                ok = materialize(card,source,reply,source) == expected
                status = "ok" if ok else "mismatch"
                hits += int(ok)
            except Exception as exc:
                status = type(exc).__name__
            elapsed.append(time.monotonic()-start)
            print(f"{i+1:02} {layout} {status} {elapsed[-1]:.2f}s",flush=True)
    print(f"Verified {hits}/{len(elapsed)}, median {median(elapsed):.2f}s, max {max(elapsed):.2f}s")
    return int(hits != len(elapsed))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root:
        os.environ["STORAGE_DIR"] = root
        sys.exit(main())
