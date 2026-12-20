import fakeredis
from dialog import screen

if __name__ == "__main__":
    db = fakeredis.FakeRedis(decode_responses=True)
    print("Демо без Telegram. Для выбора кнопки введите её номер с #, например #1. Выход — /exit.")
    line = "/start"
    while line != "/exit":
        answer, rows = screen(db, 1, line)
        print("\n" + answer)
        buttons = {}
        for row in rows:
            labels = []
            for name in row:
                if "PDF" in name:
                    continue
                key = f"#{len(buttons) + 1}"
                buttons[key] = name
                labels.append(f"{key} {name}")
            if labels:
                print("   ".join(labels))
        line = input("> ").strip()
        line = buttons.get(line, line)
