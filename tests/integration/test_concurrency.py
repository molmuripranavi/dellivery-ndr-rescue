from concurrent.futures import ThreadPoolExecutor

from tests.conftest import Chat


def test_many_customers_at_once(client, chat, tms):
    awbs = [tms.add(f"DLV{number}") for number in range(60)]

    def talk(awb: str) -> str:
        mine = Chat(client, tms)
        mine.start(awb)
        mine.say("tomorrow morning")
        return mine.say("yes")

    with ThreadPoolExecutor(60) as pool:
        assert all(reply.startswith("Done.") for reply in pool.map(talk, awbs))


def test_the_same_yes_sent_many_times_at_once_books_once(client, chat, tms):
    tms.add()
    chat.start()
    chat.say("tomorrow morning")
    with ThreadPoolExecutor(10) as pool:
        list(pool.map(chat.say, ["yes"] * 10))
    assert tms.events() == ["REATTEMPT_SCHEDULED"]
