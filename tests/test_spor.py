"""Правила спора без Telegram: итоги, перенос, выход, перезапуск, удаление."""
import pytest

from spor import ASK_AGAIN, DAY, HOUR, VOTE_TIME, Refuse, Spor

T, A, R, F1, F2, G = 1_800_000_000.0, 1, 2, 3, 4, -100
DUE = T + 100 * DAY


def make(s=None, chat=G, stake="печёт блины", due=DUE):
    s = s or Spor()
    for u, n in ((A, "Аня"), (R, "Ваня"), (F1, "Петя"), (F2, "Маша")):
        s.meet(u, n)
    bet = s.draft(chat, A, T, "он не бросит")
    s.set(bet["id"], due=due, stake=stake)
    s.publish(bet["id"], A, T)
    s.accept(bet["id"], R, T)
    pump(s, T)
    return s, bet["id"]


def pump(s, now):
    """Все события к этому моменту: что показал бы бот."""
    out = []
    while rows := s.due_events(now):
        for e in rows:
            kind = s.claim(e, now)
            if kind:
                out.append((e["dest"], kind))
    return out


def asked(**kw):
    s, b = make(**kw)
    s.set_chat(G, rare=0)
    assert (kw.get("chat", G) or A, "ask") in pump(s, DUE)
    return s, b


def status(s, b):
    row = s.bet(b)
    return row["status"], row["winner"], row["how"]


@pytest.mark.parametrize("value,winner", [("a", "a"), ("r", "r"), ("draw", "draw")])
def test_agree(value, winner):
    s, b = asked()
    assert s.answer(b, A, value, DUE) == "wait"
    assert s.answer(b, R, value, DUE) == "done"
    assert status(s, b) == ("done", winner, "agree")
    assert pump(s, DUE) == [(G, "result")]
    assert pump(s, DUE + 3 * DAY) == ([] if winner == "draw" else [(G, "penalty")])
    assert pump(s, DUE + 90 * DAY) == []


def test_answer_too_early_and_strangers():
    s, b = make()
    with pytest.raises(Refuse):
        s.answer(b, A, "a", T)
    s, b = asked()
    with pytest.raises(Refuse):
        s.answer(b, F1, "a", DUE)


def test_clash_goes_to_vote_then_majority():
    s, b = asked()
    s.answer(b, A, "a", DUE)
    assert s.answer(b, R, "r", DUE) == "vote"
    assert pump(s, DUE) == [(G, "vote")]
    with pytest.raises(Refuse):
        s.vote(b, A, "a")
    s.vote(b, F1, "a")
    s.vote(b, F1, "r")  # передумал, голос один
    s.vote(b, F2, "r")
    assert s.counts(b, "votes") == {"a": 0, "r": 2}
    assert pump(s, DUE + VOTE_TIME) == [(G, "result")]
    assert status(s, b) == ("done", "r", "vote")


def test_vote_tie_is_draw_and_sides_can_settle():
    s, b = asked()
    s.answer(b, A, "a", DUE); s.answer(b, R, "r", DUE)
    pump(s, DUE + VOTE_TIME)
    assert status(s, b) == ("done", "draw", "vote")
    s, b = asked()
    s.answer(b, A, "a", DUE); s.answer(b, R, "r", DUE)
    assert s.answer(b, A, "draw", DUE) == "clash"
    assert s.answer(b, R, "draw", DUE) == "done"
    assert status(s, b) == ("done", "draw", "agree")


def test_private_clash_has_no_vote():
    s, b = asked(chat=None)
    s.answer(b, A, "a", DUE)
    assert s.answer(b, R, "r", DUE) == "clash"
    assert s.answer(b, R, "a", DUE) == "done"


def test_silence():
    s, b = asked()
    assert pump(s, DUE + ASK_AGAIN) == [(G, "ask2")]
    pump(s, DUE + 2 * ASK_AGAIN)
    assert status(s, b) == ("closed", None, "silence")
    s, b = asked()  # один настаивает, второй молчит: решает чат
    s.answer(b, A, "a", DUE)
    pump(s, DUE + ASK_AGAIN)
    assert (G, "vote") in pump(s, DUE + 2 * ASK_AGAIN)
    s, b = asked()  # один сам признал правоту второго
    s.answer(b, A, "r", DUE)
    assert pump(s, DUE + ASK_AGAIN) == [(G, "result")]
    assert status(s, b) == ("done", "r", "conceded")


def test_postpone_needs_consent():
    s, b = asked()
    s.answer(b, A, "a", DUE)
    new = DUE + 30 * DAY
    s.offer(b, A, new, DUE)
    with pytest.raises(Refuse):
        s.settle_offer(b, A, True, int(new), DUE)
    with pytest.raises(Refuse):
        s.settle_offer(b, R, True, int(new) + 1, DUE)  # кнопка от прежнего предложения
    s.settle_offer(b, R, True, int(new), DUE)
    assert status(s, b)[0] == "active" and not s.all("SELECT * FROM answers")
    assert pump(s, new - HOUR) == []
    assert pump(s, new) == [(G, "ask")]
    s.offer(b, R, new + 30 * DAY, new)
    s.settle_offer(b, A, False, int(new + 30 * DAY), new)
    assert status(s, b)[0] == "asking"


def test_accept_rules():
    s = Spor()
    s.meet(R, "Ваня")
    b = s.draft(G, A, T, "x", target=R)["id"]
    with pytest.raises(Refuse):
        s.publish(b, A, T)  # нет срока
    s.set(b, due=DUE)
    with pytest.raises(Refuse):
        s.publish(b, R, T)
    s.publish(b, A, T)
    for who in (A, F1):
        with pytest.raises(Refuse):
            s.accept(b, who, T)
    s.accept(b, R, T)
    with pytest.raises(Refuse):
        s.accept(b, R, T)


def test_takes_close_at_half():
    s, b = make()
    s.take(b, F1, "a", T + 49 * DAY)
    with pytest.raises(Refuse):
        s.take(b, F2, "a", T + 51 * DAY)
    with pytest.raises(Refuse):
        s.take(b, A, "a", T)


def test_restart_keeps_everything_and_never_repeats(tmp_path):
    path = tmp_path / "s.db"
    s, b = make(Spor(path))
    s.set_chat(G, rare=0)
    s.db.close()
    s = Spor(path)  # перезапуск до срока
    assert pump(s, DUE) == [(G, "ask")]
    s.db.close()
    s = Spor(path)  # перезапуск после вопроса
    assert pump(s, DUE + HOUR) == []
    s.answer(b, A, "a", DUE); s.answer(b, R, "a", DUE)
    s.db.close()
    s = Spor(path)  # упали между решением и объявлением
    assert pump(s, DUE + HOUR) == [(G, "result")]
    s.db.close()
    s = Spor(path)
    assert pump(s, DUE + 5 * DAY) == [(G, "penalty")]
    s.db.close()
    assert pump(Spor(path), DUE + 6 * DAY) == []


def test_long_downtime_skips_stale_rare():
    s, b = make()
    assert pump(s, DUE + 400 * DAY)[0] == (G, "ask")  # «экватор» и годовщина протухли, вопрос жив


def test_rare_gap_and_switch():
    s, b = make()
    s2, b2 = make(s)
    assert [k for _, k in pump(s, T + 50 * DAY)] == ["half"]
    s.set_chat(G, rare=0)
    s3 = make()[0]
    s3.set_chat(G, rare=0)
    assert pump(s3, T + 50 * DAY) == []


def test_anniversary_once():
    s, b = asked()
    s.answer(b, A, "a", DUE); s.answer(b, R, "a", DUE)
    pump(s, DUE + 10 * DAY)
    s.set_chat(G, rare=1)
    assert pump(s, T + 365 * DAY) == [(G, "year")]
    assert pump(s, T + 366 * DAY) == []


def test_leave():
    s, b = make()
    s.take(b, F1, "a", T)
    assert s.leave(b, F1, T) == "take"
    with pytest.raises(Refuse):
        s.leave(b, F2, T)
    assert s.leave(b, R, T) == "closed"
    assert pump(s, T) == [(G, "result")] and s.top(G, False) == []
    assert pump(s, DUE + 400 * DAY) == []


def test_top_counts_takes():
    s, b = make()
    s.take(b, F1, "a", T)
    pump(s, DUE)
    s.answer(b, A, "a", DUE); s.answer(b, R, "a", DUE)
    assert s.top(G, False) == [(A, 1, 1), (F1, 1, 1), (R, 0, 1)]
    assert s.top(-5, False) == []


def test_open_expires():
    s = Spor()
    b = s.draft(G, A, T, "x")["id"]
    s.set(b, due=DUE)
    s.publish(b, A, T)
    assert pump(s, T + 7 * DAY) == [(G, "expired")]


def test_forget():
    s, b = make(chat=None)
    assert s.forget(R, T) == [A]
    assert not s.one("SELECT 1 FROM bets") and not s.one("SELECT 1 FROM events") and not s.one("SELECT 1 FROM people WHERE id=?", R)
    s, b = asked()
    s.answer(b, A, "a", DUE); s.answer(b, R, "a", DUE)
    assert s.forget(R, DUE) == []
    row = s.bet(b)
    assert (row["topic"], row["stake"], row["rival"]) == ("", "", None) and s.top(G, False) == [(A, 1, 1)]
    s.forget(A, DUE)
    assert not s.one("SELECT 1 FROM bets")


def test_migrate_and_kicked():
    s, b = make()
    s.migrate(G, -999)
    assert s.bet(b)["chat"] == -999
    s.set_chat(-999, rare=0)
    s.presence(-999, False, T)
    assert pump(s, DUE) == []
    s.presence(-999, True, T)
    assert pump(s, DUE) == [(-999, "ask")]
    s.presence(-999, False, DUE)
    s.clean(DUE + 31 * DAY)
    assert not s.one("SELECT 1 FROM bets") and not s.one("SELECT 1 FROM chats")


def test_limits():
    s = Spor()
    for _ in range(20):
        s.draft(G, A, T, "x")
    with pytest.raises(Refuse):
        s.draft(G, A, T, "x")
    s.draft(G, A, T + 2 * DAY, "x")
    s.clean(T + 1.5 * DAY)
    assert s.one("SELECT COUNT(*) n FROM bets")["n"] == 1


def test_timezone():
    from datetime import datetime
    s = Spor()
    s.set_chat(G, tz="Asia/Vladivostok")
    s.set_chat(A, tz="Europe/Kaliningrad")
    noon = datetime(2027, 6, 1, 12)
    assert s.stamp(A, noon) - s.stamp(G, noon) == 8 * HOUR
