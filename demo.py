import fakeredis
from dialog import reply

if __name__ == "__main__":
    db = fakeredis.FakeRedis(decode_responses=True)
    print(reply(db, 1, "/start"))
    print("Демо в памяти. Для выхода введите /exit.")
    print(reply(db, 1, "/calc"))
    while (line := input("> ")) != "/exit":
        print(reply(db, 1, line))
