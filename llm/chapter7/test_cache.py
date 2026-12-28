import json
from types import SimpleNamespace

import pytest
from sqlalchemy import text as sql

import assistant
import cache
import docs
from cache import cached_answer
from database import engine
from helpers import FakeEmbed, FakeModel, add_document

MEMBER = SimpleNamespace(role="member")
ADMIN = SimpleNamespace(role="admin")
QUESTION = "Who approves a refund?"
FIVE_DAYS = {"answer": "Five days.", "sources": [{"document_id": 1, "title": "Refund timing"}]}
NO_ANSWER = {"answer": "I do not know.", "sources": []}


def use(monkeypatch, *answers, model=FakeModel):
    embedder = FakeEmbed(["refund", "warranty"])
    fake = model(*answers)
    monkeypatch.setattr(assistant, "embed", embedder.embed)
    monkeypatch.setattr(assistant, "ask", fake.ask)
    return embedder, fake


def reply(answer, *sources):
    return json.dumps({"answer": answer, "sources": list(sources)})


def run(statement, **values):
    with engine.begin() as connection:
        return connection.execute(sql(statement), values)


def make_staff():
    run("UPDATE documents SET metadata = CAST(:staff AS jsonb)", staff='{"audience": "staff"}')


def make_saved_rows_look_current():
    spec = assistant.embed_spec
    run("UPDATE public.answer_cache SET stamp = " + cache.STAMP_SQL, host=spec["host"], model=spec["model"])


def test_the_same_question_with_other_spaces_calls_no_model(client, monkeypatch):
    embedder, model = use(monkeypatch, reply("Five days.", 1))
    add_document(embedder, "Refund timing", "A refund takes five days.")
    embedder.calls.clear()

    first = cached_answer(MEMBER, "  Who approves   a refund? ")
    second = cached_answer(MEMBER, QUESTION)

    assert first == second == FIVE_DAYS
    assert embedder.calls == [[QUESTION]]
    assert len(model.calls) == 1
    assert f"<question>{QUESTION}</question>" in model.calls[0][-1]["content"]


def test_another_question_gets_its_own_answer(client, monkeypatch):
    embedder, model = use(monkeypatch, reply("Five days.", 1), reply("A team lead.", 1))
    add_document(embedder, "Refund timing", "A refund takes five days.")

    assert cached_answer(MEMBER, "How long does a refund take?")["answer"] == "Five days."
    assert cached_answer(MEMBER, QUESTION)["answer"] == "A team lead."
    assert "How long does a refund take?" in model.calls[0][-1]["content"]
    assert QUESTION in model.calls[1][-1]["content"]


def test_other_letters_are_another_question(client, monkeypatch):
    embedder, model = use(monkeypatch, reply("Five days.", 1), reply("Five days.", 1))
    add_document(embedder, "Refund timing", "A refund takes five days.")

    cached_answer(MEMBER, QUESTION)
    cached_answer(MEMBER, QUESTION.upper())

    assert len(model.calls) == 2


def test_a_member_does_not_get_the_answer_of_an_admin(client, monkeypatch):
    embedder, model = use(monkeypatch, reply("Five days.", 1), reply("Ask zebra-7391.", 2))
    add_document(embedder, "Refund timing", "A refund takes five days.")
    add_document(embedder, "Staff guide", "A refund above 500 dollars needs zebra-7391.", audience="staff")

    answers = [cached_answer(reader, QUESTION) for reader in (MEMBER, ADMIN, MEMBER, ADMIN)]

    assert answers[0] == answers[2] == FIVE_DAYS
    assert answers[1] == answers[3] == {"answer": "Ask zebra-7391.", "sources": [{"document_id": 2, "title": "Staff guide"}]}
    assert len(model.calls) == 2
    assert "zebra-7391" not in str(model.calls[0])


def test_other_roles_do_not_get_the_answer_of_an_admin(client, monkeypatch):
    embedder, model = use(monkeypatch, reply("Ask zebra-7391.", 2), reply("Five days.", 1))
    add_document(embedder, "Refund timing", "A refund takes five days.")
    add_document(embedder, "Staff guide", "A refund above 500 dollars needs zebra-7391.", audience="staff")

    assert "zebra-7391" in cached_answer(ADMIN, QUESTION)["answer"]
    for role in ("customer", "guest", "member"):
        assert cached_answer(SimpleNamespace(role=role), QUESTION) == FIVE_DAYS
    assert len(model.calls) == 2


def test_no_answer_is_saved_too(client, monkeypatch):
    embedder, model = use(monkeypatch)

    assert cached_answer(MEMBER, QUESTION) == cached_answer(MEMBER, QUESTION) == NO_ANSWER
    assert len(embedder.calls) == 1


def test_a_new_audience_stops_the_saved_answer(client, monkeypatch):
    embedder, model = use(monkeypatch, reply("Five days.", 1))
    add_document(embedder, "Refund timing", "A refund takes five days.")
    assert cached_answer(MEMBER, QUESTION) == FIVE_DAYS
    make_staff()

    assert cached_answer(MEMBER, QUESTION) == NO_ANSWER


def test_a_new_audience_of_another_document_stops_the_saved_answer(client, monkeypatch):
    embedder, model = use(monkeypatch, reply("Five days.", 1), reply("Five days.", 1))
    add_document(embedder, "Refund timing", "A refund takes five days.")
    add_document(embedder, "Refund news", "A refund can take more days in December.")
    cached_answer(MEMBER, QUESTION)
    run("UPDATE documents SET metadata = CAST(:staff AS jsonb) WHERE id = 2", staff='{"audience": "staff"}')

    assert cached_answer(MEMBER, QUESTION) == FIVE_DAYS
    assert len(model.calls) == 2
    assert "December" not in str(model.calls[1])


def test_a_changed_document_stops_the_saved_answer(client, monkeypatch):
    embedder, model = use(monkeypatch, reply("Five days.", 1), reply("Six days.", 1))
    add_document(embedder, "Refund timing", "A refund takes five days.")
    cached_answer(MEMBER, QUESTION)
    run("UPDATE documents SET content = 'A refund takes six days.'")

    assert cached_answer(MEMBER, QUESTION)["answer"] == "Six days."


def test_a_changed_chunk_stops_the_saved_answer(client, monkeypatch):
    embedder, model = use(monkeypatch, reply("Five days.", 1), reply("Six days.", 1))
    add_document(embedder, "Refund timing", "A refund takes five days.")
    cached_answer(MEMBER, QUESTION)
    run("UPDATE public.document_chunks SET content = 'A refund takes six days.'")

    assert cached_answer(MEMBER, QUESTION)["answer"] == "Six days."


@pytest.mark.parametrize("name, value", [
    ("MIN_SCORE", 0.1),
    ("MAX_SOURCE_CHARS", 2000),
    ("DOCS_INSTRUCTIONS", "Answer in one word."),
    ("model", "another-model"),
    ("client", SimpleNamespace(base_url="https://another.example/v1")),
])
def test_a_new_setting_of_the_assistant_stops_the_saved_answer(client, monkeypatch, name, value):
    embedder, model = use(monkeypatch, reply("Five days.", 1), reply("Six days.", 1))
    add_document(embedder, "Refund timing", "A refund takes five days.")
    cached_answer(MEMBER, QUESTION)
    monkeypatch.setattr(assistant, name, value)

    assert cached_answer(MEMBER, QUESTION)["answer"] == "Six days."


@pytest.mark.parametrize("name, value", [("host", "another.example"), ("model", "another-embed"), ("size", 99)])
def test_a_new_embedding_setting_stops_the_saved_answer(client, monkeypatch, name, value):
    embedder, model = use(monkeypatch, reply("Five days.", 1), reply("Six days.", 1))
    add_document(embedder, "Refund timing", "A refund takes five days.")
    embedder.calls.clear()
    cached_answer(MEMBER, QUESTION)
    monkeypatch.setitem(assistant.embed_spec, name, value)
    cached_answer(MEMBER, QUESTION)

    assert len(embedder.calls) == 2


def test_a_new_version_stops_the_saved_answer(client, monkeypatch):
    embedder, model = use(monkeypatch, reply("Five days.", 1), reply("Six days.", 1))
    add_document(embedder, "Refund timing", "A refund takes five days.")
    cached_answer(MEMBER, QUESTION)
    monkeypatch.setattr(cache, "VERSION", cache.VERSION + 1)

    assert cached_answer(MEMBER, QUESTION)["answer"] == "Six days."


def test_an_error_is_not_saved(client, monkeypatch):
    embedder, model = use(monkeypatch, "no json", reply("Five days.", 1))
    add_document(embedder, "Refund timing", "A refund takes five days.")

    with pytest.raises(assistant.AnswerError):
        cached_answer(MEMBER, QUESTION)

    assert run("SELECT count(*) FROM public.answer_cache").scalar() == 0
    assert cached_answer(MEMBER, QUESTION) == FIVE_DAYS


def test_a_saved_answer_is_checked_against_the_rights_of_now(client, monkeypatch):
    embedder, model = use(monkeypatch, reply("Five days.", 1))
    add_document(embedder, "Refund timing", "A refund takes five days.")
    cached_answer(MEMBER, QUESTION)
    make_staff()
    make_saved_rows_look_current()

    assert cached_answer(MEMBER, QUESTION) == NO_ANSWER


def test_a_saved_answer_with_a_deleted_source_is_not_used(client, monkeypatch):
    embedder, model = use(monkeypatch, reply("Five days.", 1))
    add_document(embedder, "Refund timing", "A refund takes five days.")
    cached_answer(MEMBER, QUESTION)
    run("DELETE FROM documents")
    make_saved_rows_look_current()

    assert cached_answer(MEMBER, QUESTION) == NO_ANSWER


class ChangesTheRights(FakeModel):
    def ask(self, client, model, messages, response_format=None):
        make_staff()
        return super().ask(client, model, messages, response_format)


def test_a_change_during_the_answer_is_not_saved_as_current(client, monkeypatch):
    embedder, model = use(monkeypatch, reply("Five days.", 1), model=ChangesTheRights)
    add_document(embedder, "Refund timing", "A refund takes five days.")
    cached_answer(MEMBER, QUESTION)

    assert cached_answer(MEMBER, QUESTION) == NO_ANSWER


class ChangesTheText(FakeModel):
    def ask(self, client, model, messages, response_format=None):
        if not self.calls:
            run("UPDATE documents SET content = 'A refund takes six days.'")
        return super().ask(client, model, messages, response_format)


def test_a_new_text_during_the_answer_is_not_saved_as_current(client, monkeypatch):
    embedder, model = use(monkeypatch, reply("Five days.", 1), reply("Six days.", 1), model=ChangesTheText)
    add_document(embedder, "Refund timing", "A refund takes five days.")
    cached_answer(MEMBER, QUESTION)

    assert cached_answer(MEMBER, QUESTION)["answer"] == "Six days."
