"""Локальный прогон T1. Все решения принимает оператор в терминале."""
import argparse
import getpass
import json
import os
from pathlib import Path
import sys
import tempfile
import warnings

from . import Agent, Blocked, SITE
from .editors import Ollama, Qwen, TestEditor
from .examples import demo_messages


def export(root, files):
    root.mkdir()
    for name in SITE:
        (root / name).write_bytes(files[name].encode())


def main(*, connection_factory=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs="?", type=Path, help="Папка с messages.json и site/")
    parser.add_argument("run", nargs="?", type=Path, help="Новая папка для результатов")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--qwen", action="store_true", help="Живой вызов Qwen ТУСУРа")
    modes.add_argument("--local", action="store_true", help="Локальная Qwen3 8B через Ollama")
    args = parser.parse_args()
    if (args.case is None) != (args.run is None):
        parser.error("Укажите обе папки или запустите демо без аргументов.")
    if args.case is None:
        site = Path(__file__).resolve().parents[1] / "site_seed"
        messages = demo_messages()
        with tempfile.TemporaryDirectory(prefix="open-city-demo-") as temp:
            print("Демо на отдельной копии. Результаты доступны до выхода из программы.")
            return run(args, site, messages, Path(temp) / "demo", connection_factory)
    messages = json.loads((args.case / "messages.json").read_text(encoding="utf-8"))
    return run(args, args.case / "site", messages, args.run, connection_factory)


def run(args, site, messages, folder_root, connection_factory):
    row = next(item for item in messages if item["id"] == "T1")
    if folder_root.exists():
        raise Blocked("Для нового прогона выберите новую папку.")
    if args.qwen:
        if not sys.stdin.isatty():
            raise Blocked("Запустите живой режим в интерактивном терминале.")
        base = os.getenv("QWEN_BASE_URL") or input("HTTPS-адрес API ТУСУРа > ").strip()
        ca = os.getenv("QWEN_CA_FILE") or input("Путь к сертификату ТУСУРа > ").strip()
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            key = os.getenv("QWEN_API_KEY") or getpass.getpass("Ключ Qwen (ввод скрыт) > ")
        editor = Qwen(base, Path(ca).expanduser(), key, connection_factory=connection_factory)
        print("Qwen API. После подтверждения будут отправлены карточка, index.html и комментарий.")
    elif args.local:
        editor = Ollama()
        print("Локальная Qwen3 8B. После подтверждения отправим карточку и index.html на этот компьютер.")
    else:
        editor = TestEditor()
        print("ТЕСТ. Ответ подставляет Python, запросов к модели нет.")
    folder_root.mkdir(parents=True, mode=0o700)
    agent = Agent(folder_root / "agent.sqlite", editor)
    agent.initialize(site)
    task_id = agent.create(row["message"], row["id"])
    card = agent.task(task_id)["card"]
    print(json.dumps(card, ensure_ascii=False, indent=2))
    if input("Подтвердить карточку и запустить редактор? [да/нет] > ").strip() != "да":
        return
    agent.confirm(task_id, card)
    while True:
        try:
            number = agent.propose(task_id)
        except Blocked as error:
            print(error)
            if input("Повторить? [да/нет] > ").strip() == "да":
                continue
            return
        review = agent.review(task_id, number)
        folder = folder_root / f"preview-{number}"
        export(folder, review["files"])
        print(review["diff"])
        print("Предпросмотр", (folder / "index.html").resolve())
        decision = input("После просмотра введите «принять», «вернуть» или «стоп» > ").strip()
        if decision == "вернуть":
            agent.reject(task_id, number, input("Комментарий > "))
            continue
        if decision != "принять":
            return
        agent.apply(task_id, number, review["token"])
        export(folder_root / "accepted", agent.working_files())
        print("Принята попытка", number)
        if input("Откатить принятую правку? [да/нет] > ").strip() == "да":
            agent.rollback(task_id, number)
            export(folder_root / "rolled-back", agent.working_files())
            print("Восстановлен снимок.")
        return


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, getpass.GetPassWarning) as error:
        sys.exit(str(error))
    except (EOFError, KeyboardInterrupt):
        sys.exit("Прогон остановлен.")
