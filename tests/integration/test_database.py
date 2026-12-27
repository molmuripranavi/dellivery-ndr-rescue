import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.db.models import Base, Conversation, Message, MessageSender, Shipment
from app.db.session import get_engine


def make_conversation(session) -> Conversation:
    conversation = Conversation(ndr_id="N1", shipment=Shipment(awb="TEST-1"))
    session.add(conversation)
    session.flush()
    return conversation


def test_models_match_migrations(database, alembic_config):
    command.check(alembic_config)  # raises if a model change has no migration


def test_migrations_can_be_undone_and_reapplied(database, alembic_config):
    command.downgrade(alembic_config, "base")
    assert inspect(get_engine()).get_table_names() == ["alembic_version"]
    command.upgrade(alembic_config, "head")


def test_messages_keep_their_order(session):
    conversation = make_conversation(session)
    for body in ("नमस्ते", "kal bhej do", "வணக்கம்"):
        session.add(Message(conversation=conversation, sender=MessageSender.CUSTOMER, body=body))
        session.flush()
    session.expire_all()
    assert [m.body for m in conversation.messages] == ["नमस्ते", "kal bhej do", "வணக்கம்"]
    assert conversation.state == "OPEN"


def test_duplicate_incoming_message_is_rejected(session):
    conversation = make_conversation(session)
    for _ in range(2):
        session.add(
            Message(conversation=conversation, external_id="m1", sender="CUSTOMER", body="hi")
        )
    with pytest.raises(IntegrityError):
        session.flush()


def test_unknown_state_is_rejected(session):
    conversation = make_conversation(session)
    conversation.state = "MADE_UP"
    with pytest.raises(IntegrityError):
        session.flush()


def test_duplicate_awb_is_rejected(session):
    session.add_all([Shipment(awb="TEST-1"), Shipment(awb="TEST-1")])
    with pytest.raises(IntegrityError):
        session.flush()


def test_personal_details_are_unreadable_in_the_database(chat, tms):
    """The website says these are encrypted, so check the stored bytes."""
    tms.add()
    chat.start()
    chat.say("my secret message about tomorrow morning")
    chat.say("yes")
    with get_engine().connect() as connection:
        stored = ""
        for table in Base.metadata.sorted_tables:
            query = text(f'SELECT CAST(t AS text) FROM "{table.name}" t')  # noqa: S608
            stored += " ".join(connection.scalars(query))
    assert "DLV1" in stored
    address = tms.shipments["DLV1"]["address"]["line1"]
    for private in ("my secret message", address, "9876543210", "Asha"):
        assert private not in stored
