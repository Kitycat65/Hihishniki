"""Run three synthetic reviews with a scripted generate function."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.services.criterion_review import examine_criteria


def test_generate(_system, data, fields):
    reply = {"extra_changes": "[]"}
    if "c0" in fields:
        after = next(line for line in data["diff"]["index.html"].splitlines()
                     if line.split(" ", 2)[1] == "+")
        reply["c0"] = f"supported|{after.split(' ', 1)[0]}|В шаблоне кнопки появилась согласованная подпись."
    return reply


def main():
    original = '<a href="lesson.html?id=7">Далее</a>\n'
    renamed = original.replace("Далее", "Открыть карточку")
    base = dict(title="Замена подписи кнопки", page="Каталог", files=["index.html"],
                operation="label", change="Заменить подпись кнопки, сохранив ссылку.",
                before="Далее", after="Открыть карточку")
    criteria = ["Шаблон кнопки содержит новую подпись «Открыть карточку».",
                "Ссылка на карточку сохранена без изменений."]
    examples = [
        ("T1 · подпись заменена, адрес сохранён", renamed, criteria, "ok"),
        ("T1 · подпись заменена, адрес изменён", renamed.replace("id=7", "id=8"), criteria, "concern"),
        ("T1 · дополнительно нужно проверить ширину", renamed,
         [*criteria, "На ширине 375 px нет горизонтальной прокрутки."], "uncertain"),
    ]
    print("ТЕСТОВЫЙ РЕЖИМ · синтетические данные · ответы generate заданы скриптом\n")
    for label, updated, checks, expected in examples:
        card = dict(base, acceptance_checks=checks)
        changes = [dict(path="index.html", before=original, after=updated)]
        result = examine_criteria(test_generate, card, changes)
        if result["verdict"] != expected:
            raise RuntimeError(f"{label}: ожидался {expected}, получен {result['verdict']}")
        print(label)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        print()


if __name__ == "__main__":
    main()
