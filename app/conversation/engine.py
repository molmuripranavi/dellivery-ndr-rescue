"""Decides what to do with each customer message.

The rule that matters most: nothing is sent to the TMS (except an opt-out) until the exact change
has been read back to the customer and they have said yes.
"""

import logging
import re
from collections.abc import Callable
from datetime import date, datetime, timedelta

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.conversation import ai, schedule
from app.conversation.address import AddressDetails
from app.conversation.templates import day_name, opening_key, say, slot_name
from app.conversation.understand import Intent, Understanding, understand
from app.db.models import (
    AiCall,
    Conversation,
    ConversationState,
    Message,
    MessageSender,
    OptOut,
    TmsWrite,
    WriteStatus,
)
from app.safety.opt_out import OptOutSignal, detect_opt_out
from app.tms import writeback
from app.tms.client import TmsClient, TmsUnavailable
from app.tms.feed import latest_ndr, store_ndr

logger = logging.getLogger(__name__)

State = ConversationState

# First three PIN digits of the cities in the pilot, so a new PIN can correct the city too.
_CITY_BY_PIN = {
    "110": "Delhi", "226": "Lucknow", "302": "Jaipur", "400": "Mumbai", "411": "Pune",
    "500": "Hyderabad", "560": "Bengaluru", "600": "Chennai", "641": "Coimbatore", "800": "Patna",
}  # fmt: skip
_TAMIL_NADU = {"Chennai", "Coimbatore"}


# While we collect any of these, a reply may contain an address.
_ADDRESS_STEPS = {"address", "line1", "landmark", "pincode", "city"}

WAITING_STATES = [
    State.OPEN,
    State.DIAGNOSING,
    State.AWAITING_DETAILS,
    State.AWAITING_CONFIRMATION,
]


class ContactNotAllowed(Exception):
    """The customer has asked us to stop messaging them."""


def start(
    session: Session, tms: TmsClient, awb: str, api_key: str, *, source: str
) -> tuple[Conversation, list[str]]:
    ndr = tms.get_ndr(awb)
    shipment = tms.get_shipment(awb)
    event = store_ndr(session, ndr, "eval" if source == "eval" else "feed")
    # STOP covers all of a customer's orders. The evaluation API relies on the TMS flag alone,
    # because every test shipment made in the sandbox has the same phone number.
    if source != "eval" and session.get(OptOut, event.phone_hash):
        raise ContactNotAllowed

    # Booking a slot closes the NDR. If one is open, any slot still shown is from before the parcel
    # failed again, so it no longer counts.
    slot = shipment.get("next_attempt")
    used_slot = slot if ndr.get("status") == "open" else None
    # This failure replaces any unanswered conversation about an earlier one.
    session.execute(
        update(Conversation)
        .where(
            Conversation.shipment_id == event.shipment_id,
            Conversation.ndr_id != event.ndr_id,
            Conversation.state.in_(WAITING_STATES),
        )
        .values(state=State.RESOLVED)
    )
    conversation = Conversation(
        shipment_id=event.shipment_id,
        ndr_id=event.ndr_id,
        source=source,
        tms_api_key=api_key,
        language=_first_language(ndr),
        state=State.OPEN,
        context={
            "awb": awb,
            "name": ndr["customer"]["name"],
            "brand": ndr["brand"],
            "reason_code": ndr["reason_code"],
            "remark": ndr.get("courier_remark") or "",
            "amount": shipment.get("cod_amount"),
            "payment_mode": shipment["payment_mode"],
            "address": shipment["address"],
            "booked": None if used_slot else slot,
            "used_slot": used_slot,
        },
    )
    session.add(conversation)
    session.flush()
    replies = _Turn(session, tms, conversation, schedule.india_now()).open(shipment)
    _save_replies(session, conversation, replies)
    return conversation, replies


def reply_to(session: Session, tms: TmsClient, conversation: Conversation, text: str) -> list[str]:
    add_message(session, conversation, MessageSender.CUSTOMER, text)
    session.commit()
    replies = _Turn(session, tms, conversation, schedule.india_now()).handle(text)
    _save_replies(session, conversation, replies)
    return replies


def retry_writes(session: Session, tms: TmsClient, conversation: Conversation) -> None:
    """Background: finish changes whose result we never learned, and tell the customer."""
    turn = _Turn(session, tms, conversation, schedule.india_now())
    replies = turn.retry_unfinished()
    _save_replies(session, conversation, [" ".join(replies)] if replies else [])


def remind(session: Session, tms: TmsClient, conversation: Conversation) -> None:
    """Background: send the single reminder."""
    turn = _Turn(session, tms, conversation, schedule.india_now())
    conversation.reminded_at = func.now()
    _save_replies(session, conversation, [turn.reminder()])


def give_to_desk(conversation: Conversation, reason: str) -> None:
    conversation.state = State.NEEDS_REVIEW
    conversation.attention = reason


def take_over(conversation: Conversation) -> None:
    conversation.state = State.HUMAN_TAKEOVER
    conversation.attention = None


def give_back(conversation: Conversation) -> None:
    """Let the agent continue where it left off."""
    if conversation.context.get("proposal"):
        conversation.state = State.AWAITING_CONFIRMATION
    elif conversation.context.get("collecting"):
        conversation.state = State.AWAITING_DETAILS
    else:
        conversation.state = State.RESOLVED if conversation.outcome else State.DIAGNOSING
    conversation.attention = None


def add_message(
    session: Session, conversation: Conversation, sender: MessageSender, body: str
) -> None:
    session.add(Message(conversation_id=conversation.id, sender=sender, body=body))
    conversation.last_message_at = func.now()
    conversation.last_sender = sender


def _save_replies(session: Session, conversation: Conversation, replies: list[str]) -> None:
    for body in replies:
        add_message(session, conversation, MessageSender.AGENT, body)
    session.commit()


def _first_language(ndr: dict) -> str:
    preferred = ndr["customer"].get("preferred_language")
    if preferred in ("en", "hi", "hinglish", "ta"):
        return preferred
    return "ta" if ndr["address"].get("city") in _TAMIL_NADU else "en"


class _Turn:
    """Handles one incoming message."""

    def __init__(self, session: Session, tms: TmsClient, conversation: Conversation, now: datetime):
        self.session = session
        self.tms = tms
        self.conversation = conversation
        self.now = now

    # --- Entry points ---

    def open(self, shipment: dict) -> list[str]:
        if shipment.get("opted_out"):
            self._state(State.OPTED_OUT)
            return []
        greeting = self._say(
            "greeting", name=self.context["name"].split()[0], brand=self.context["brand"]
        )
        if str(shipment["status"]).startswith("RTO"):
            self.context["returned"] = True
            self._state(State.RESOLVED)
            return [f"{greeting} {self._say('already_rto')}"]
        if self.context["booked"]:
            self._state(State.RESOLVED)
            return [f"{greeting} {self._booking_message('already_booked')}"]
        if self.context["reason_code"] == "ADDRESS_ISSUE":
            self.context["collecting"] = "address"
        question = self._say(opening_key(self.context["reason_code"]))
        return [f"{greeting} {question} {self._say('stop_hint')}"]

    def handle(self, text: str) -> list[str]:
        news = self.retry_unfinished()
        if self.conversation.state == State.OPTED_OUT:
            return []
        signal = detect_opt_out(text)
        if signal == OptOutSignal.OPT_OUT:  # honoured even while a person has taken over
            return self._opt_out()
        if self.conversation.state == State.HUMAN_TAKEOVER:
            return []
        if self._waiting_for_tms():
            return [self._say("write_unknown")]

        collecting = self.context.get("collecting")
        found = understand(
            text, self.now.date(), expecting_address=collecting in ("address", "pincode", "line1")
        )
        self._follow_language(found)
        if signal == OptOutSignal.AMBIGUOUS:
            return [self._say("stop_or_cancel")]

        found = self._plain_answer(text, found, collecting)
        if found.intent == Intent.UNKNOWN:
            found = self._ask_ai(text, collecting) or found
        if found.intent == Intent.MAYBE_STOP:
            return [self._say("stop_or_cancel")]
        replies = self._act_on(found)
        if found.asked_for_money:
            replies.insert(0, self._say("no_promise"))
        self.context["turns"] = self.context.get("turns", 0) + 1
        return [" ".join([*news[:1], *replies])]

    def reminder(self) -> str:
        if self.conversation.state == State.OPEN:
            question = [self._say(opening_key(self.context["reason_code"]))]
        else:
            question = self._current_question()
        return " ".join([self._say("reminder"), *question])

    # --- Understanding helpers ---

    def _follow_language(self, found: Understanding) -> None:
        """Reply in the language the customer writes, but ignore words that prove nothing."""
        if not found.language:
            return
        says_little = found.intent in (Intent.YES, Intent.NO, Intent.THANKS)
        address_only = found.intent == Intent.ADDRESS and self.context.get("turns")
        if found.language == "en" and (says_little or address_only):
            return
        self.conversation.language = found.language

    def _plain_answer(
        self, text: str, found: Understanding, collecting: str | None
    ) -> Understanding:
        """A bare "SBI ATM" is meaningless alone, but not just after we asked for a landmark."""
        plain = re.sub(r"\s+", " ", text).strip(" .,!")
        if found.intent != Intent.UNKNOWN or not 2 < len(plain) <= 60:
            return found
        if collecting == "landmark":
            return Understanding(Intent.ADDRESS, address=AddressDetails(landmark=plain))
        if collecting == "city" and re.fullmatch(r"[^\W\d_]+(?: [^\W\d_]+){0,2}", plain):
            self.context["draft"] = {**self.context.get("draft", {}), "city": plain.title()}
            return Understanding(Intent.ADDRESS, address=AddressDetails())
        return found

    def _ask_ai(self, text: str, collecting: str | None) -> Understanding | None:
        """A second opinion on a message the rules could not understand."""
        settings = get_settings()
        if settings.anthropic_api_key is None or collecting in _ADDRESS_STEPS:
            return None  # an answer to an address question may be an address
        message = ai.safe_to_send(text, self.context["name"], self.context["address"])
        if message is None or not self._ai_allowed(settings):
            return None
        proposal = self.context.get("proposal")
        asked = f"confirm {proposal['action']}" if proposal else collecting or "what to do next"
        answer = ai.ask(
            message,
            today=self.now.date(),
            reason=self.context["reason_code"],
            last_question=asked,
        )
        found = answer.understanding
        self.session.add(
            AiCall(
                conversation_id=self.conversation.id,
                model=answer.model,
                result=found.intent if found else "NO_ANSWER",
                input_tokens=answer.input_tokens,
                output_tokens=answer.output_tokens,
                cost_inr=answer.cost_inr,
            )
        )
        self.session.commit()
        return found

    def _ai_allowed(self, settings: Settings) -> bool:
        mine = AiCall.conversation_id == self.conversation.id
        today = AiCall.created_at > func.now() - timedelta(days=1)
        total, here = self.session.execute(
            select(func.count().filter(today), func.count().filter(mine)).where(or_(today, mine))
        ).one()
        return total < settings.ai_calls_per_day and here < settings.ai_calls_per_conversation

    # --- Choosing a response ---

    def _act_on(self, found: Understanding) -> list[str]:
        if self.context.get("returned") and found.intent not in (Intent.THANKS, Intent.YES):
            return self._after_return(found)
        handlers: dict[Intent, Callable[[], list[str]]] = {
            Intent.YES: self._yes,
            Intent.NO: self._no,
            Intent.ADDRESS: lambda: self._address(found.address),
            Intent.REATTEMPT: lambda: self._reattempt(found.day, found.slot),
            Intent.PREPAID: self._prepaid,
            Intent.RTO: lambda: self._propose("rto", {"reason": "Customer declined the order"}),
            Intent.ASKED_FOR_MONEY: self._money,
            Intent.ABUSE: self._abuse,
            Intent.HUMAN: self._hand_off,
            Intent.THANKS: lambda: [self._say("thanks"), *self._current_question()],
            Intent.UNKNOWN: lambda: [self._say("redirect"), *self._current_question()],
        }
        return handlers[found.intent]()

    def _yes(self) -> list[str]:
        if proposal := self.context.get("proposal"):
            return self._carry_out(proposal["action"], proposal["payload"])
        if self.conversation.state in (State.RESOLVED, State.NEEDS_REVIEW):
            return [self._say("thanks"), self._say("anything_else")]
        if self.context.get("collecting") or self.context["reason_code"] in (
            "COD_NOT_READY",
            "CUSTOMER_REFUSED",
        ):
            return self._current_question()  # "yes" does not say which option they want
        return self._reattempt(None, None)

    def _no(self) -> list[str]:
        proposal = self.context.pop("proposal", None)
        if proposal is None:
            if (
                self.context["reason_code"] == "CUSTOMER_NOT_REACHABLE"
                and self.conversation.state == State.OPEN
            ):
                return self._propose("rto", {"reason": "Customer declined the order"})
            return self._current_question()
        for field in ("day", "slot", "draft"):
            self.context.pop(field, None)
        self.context["collecting"] = "address" if proposal["action"] == "address" else None
        self._state(State.AWAITING_DETAILS)
        question = "ask_address" if proposal["action"] == "address" else "what_to_change"
        return [self._say(question)]

    def _reattempt(self, day: date | None, slot: str | None) -> list[str]:
        if booked := self.context.get("booked"):
            message = [self._booking_message("already_booked")]
            same_day = day is None or day.isoformat() == booked["date"]
            if same_day and slot in (None, booked["slot"]):
                return message
            self._review("CHANGE_REQUEST")
            return [*message, self._say("change_booking")]

        if day:
            self.context["day"] = day.isoformat()
        if slot:
            self.context["slot"] = slot
        self.context.pop("proposal", None)
        self.context["collecting"] = "slot"
        self._state(State.AWAITING_DETAILS)

        slot = self.context.get("slot")
        days = ", ".join(
            day_name(self._language, option) for option in schedule.available_days(self.now)
        )
        if not self.context.get("day"):
            if slot:
                return [self._say("ask_day", slot=slot_name(self._language, slot), days=days)]
            return [self._say("ask_day_and_slot", days=days)]
        chosen = date.fromisoformat(self.context["day"])
        if problem := schedule.day_problem(chosen, slot, self.now):
            self.context.pop("slot" if problem == "slot_over" else "day", None)
            return [self._say(problem, days=days)]
        if not slot:
            return [self._say("ask_slot", day=day_name(self._language, chosen))]
        return self._propose(
            "reattempt",
            {"date": chosen.isoformat(), "slot": slot, "note": "Confirmed by customer on chat"},
        )

    def _address(self, details: AddressDetails | None) -> list[str]:
        details = details or AddressDetails()
        draft = dict(self.context.get("draft") or {})
        for field in ("line1", "landmark", "pincode"):
            if value := getattr(details, field):
                draft[field] = value
        self.context["draft"] = draft
        self.context.pop("proposal", None)
        self._state(State.AWAITING_DETAILS)

        if details.pincode and (problem := self._pincode_problem(details.pincode)):
            draft.pop("pincode", None)
            self.context["draft"] = draft
            return self._collect("pincode", problem, pincode=details.pincode)

        current = self.context["address"]
        house_missing = "house number" in self.context["remark"].lower()
        if not draft.get("line1") and (
            house_missing or not (draft.get("landmark") or draft.get("pincode"))
        ):
            nothing_yet = not (draft.get("landmark") or draft.get("pincode"))
            return self._collect("line1", "ask_address" if nothing_yet else "ask_line1")
        if draft.get("line1") and not draft.get("landmark"):
            return self._collect("landmark", "ask_landmark")
        if draft.get("line1") and not draft.get("pincode"):
            return self._collect("pincode", "ask_pincode")

        pincode = draft.get("pincode") or current["pincode"]
        city = draft.get("city") or _CITY_BY_PIN.get(pincode[:3])
        if not city and pincode[:3] == str(current["pincode"])[:3]:
            city = current["city"]
        if not city:
            return self._collect("city", "ask_city")

        payload = {"line1": draft.get("line1") or current["line1"], "city": city}
        landmark = draft.get("landmark") or current.get("landmark")
        if landmark and landmark != "-":
            payload["landmark"] = landmark
        payload["pincode"] = pincode
        return self._propose("address", payload)

    def _pincode_problem(self, pincode: str) -> str | None:
        if not re.fullmatch(r"[1-9]\d{5}", pincode):
            return "bad_pincode"
        try:
            return None if self.tms.is_serviceable(pincode) else "not_serviceable"
        except TmsUnavailable:
            return "try_again"

    def _prepaid(self) -> list[str]:
        if str(self.context["payment_mode"]).startswith("PREPAID"):
            return [self._say("already_prepaid"), *self._ask_for_slot_if_needed()]
        return self._propose("payment-mode", {"mode": "prepaid"})

    def _money(self) -> list[str]:
        if self.context.get("proposal") or self.context.get("collecting"):
            return self._current_question()
        return [self._say("deliver_or_return")]

    def _abuse(self) -> list[str]:
        # End politely and show it to the desk. A later sensible message is still answered.
        self._review("ABUSE")
        return [self._say("abuse")]

    def _hand_off(self, reason: str = "ASKED_FOR_HUMAN") -> list[str]:
        self.context.pop("proposal", None)
        self._review(reason)
        return [self._say("handoff")]

    def _after_return(self, found: Understanding) -> list[str]:
        if found.intent == Intent.ABUSE:
            return self._abuse()
        if found.intent in (Intent.RTO, Intent.UNKNOWN):
            return [self._say("already_rto")]
        return self._hand_off()

    def _current_question(self) -> list[str]:
        """Repeat whatever we are waiting for."""
        if proposal := self.context.get("proposal"):
            return [self._confirmation(proposal["action"], proposal["payload"])]
        collecting = self.context.get("collecting")
        if collecting == "slot":
            return self._reattempt(None, None)
        if collecting:
            return [self._say(f"ask_{collecting}")]
        if self.context.get("booked"):
            return [self._booking_message("already_booked")]
        if self.context.get("returned"):
            return []
        return [self._say("deliver_or_return")]

    def _ask_for_slot_if_needed(self) -> list[str]:
        """An address or payment change alone does not bring the courier back."""
        return [] if self.context.get("booked") else self._reattempt(None, None)

    # --- Proposing and carrying out changes ---

    def _propose(self, action: str, payload: dict) -> list[str]:
        self.context["proposal"] = {"action": action, "payload": payload}
        self.context["collecting"] = None
        self._state(State.AWAITING_CONFIRMATION)
        return [self._confirmation(action, payload)]

    def _confirmation(self, action: str, payload: dict) -> str:
        if action == "reattempt":
            return self._booking_message("confirm_reattempt", payload)
        if action == "address":
            parts = [payload["line1"]]
            if payload.get("landmark"):
                parts.append(self._say("landmark_label", landmark=payload["landmark"]))
            parts.append(f"{payload['city']} {payload['pincode']}")
            return self._say("confirm_address", address=", ".join(parts))
        if action == "payment-mode":
            return self._say("confirm_prepaid", amount=f"Rs {self.context['amount']}")
        return self._say("confirm_rto")

    def _carry_out(self, action: str, payload: dict) -> list[str]:
        if action == "reattempt":
            # The customer may confirm hours later, when the day is no longer allowed.
            chosen = date.fromisoformat(payload["date"])
            if schedule.day_problem(chosen, payload["slot"], self.now):
                return self._reattempt(None, None)
        try:
            shipment = self.tms.get_shipment(self.context["awb"])
        except TmsUnavailable:
            return [self._say("not_sent")]  # the proposal stays, so "yes" tries again

        # Somebody else, such as the desk, may have changed the shipment meanwhile.
        if str(shipment["status"]).startswith("RTO"):
            self.context.pop("proposal")
            self.context["returned"] = True
            self._state(State.RESOLVED)
            return [self._say("already_rto")]
        slot = shipment.get("next_attempt")
        if action == "reattempt" and slot and slot != self.context.get("used_slot"):
            self.context.pop("proposal")
            self.context["booked"] = slot
            self._state(State.RESOLVED)
            return self._reattempt(date.fromisoformat(payload["date"]), payload["slot"])

        if action == "reattempt" and writeback.booking_in_doubt(self.session, self.conversation):
            return self._hand_off("CHANGE_REQUEST")

        self.context.pop("proposal")
        self._state(State.WRITING)
        try:
            write = writeback.prepare(self.session, self.conversation, action, payload)
        except IntegrityError:
            # Another conversation already has a live re-attempt for this failed delivery.
            self.session.rollback()
            return self._hand_off("CHANGE_REQUEST")
        return self._send(write)

    def _send(self, write: TmsWrite) -> list[str]:
        result = writeback.send(self.session, self.tms, self.context["awb"], write)
        if write.status == WriteStatus.CONFIRMED:
            return self._after_success(write, result or {})
        if write.status == WriteStatus.UNKNOWN:
            self._review("WRITE_UNCONFIRMED")
            return [self._say("write_unknown")]
        if write.error_code in ("BAD_DATE", "BAD_SLOT"):
            self.context.pop("day", None)
            return self._reattempt(None, None)
        if write.error_code in ("BAD_PINCODE", "NOT_SERVICEABLE"):
            key = "bad_pincode" if write.error_code == "BAD_PINCODE" else "not_serviceable"
            return self._collect("pincode", key, pincode=write.payload["pincode"])
        return self._hand_off("WRITE_REFUSED")

    def _after_success(self, write: TmsWrite, result: dict) -> list[str]:
        if write.action == "reattempt":
            self.context["booked"] = {key: write.payload[key] for key in ("date", "slot")}
            self.context["collecting"] = None
            self._resolve("RESCUED")
            return [self._booking_message("done_reattempt")]
        if write.action == "rto":
            self.context["returned"] = True
            self._resolve("RETURNED")
            return [self._say("done_rto")]
        if write.action == "address":
            self.context["address"] = write.payload
            self.context.pop("draft", None)
            done = self._say("done_address")
        else:
            self.context["payment_mode"] = result.get("payment_mode", "PREPAID_PENDING")
            link = result.get("payment_link")
            done = (
                self._say("done_prepaid", link=link) if link else self._say("done_prepaid_no_link")
            )
        self._state(State.RESOLVED)
        return [done, *self._ask_for_slot_if_needed()]

    def retry_unfinished(self) -> list[str]:
        """Retry changes with an unknown result, using their original keys."""
        replies: list[str] = []
        for write in writeback.unfinished(self.session, self.conversation):
            state = self.conversation.state
            result = writeback.send(self.session, self.tms, self.context["awb"], write)
            if write.action == "opt-out" or write.status == WriteStatus.UNKNOWN:
                continue
            if write.status == WriteStatus.CONFIRMED:
                replies += self._after_success(write, result or {})
            else:
                self._review("WRITE_REFUSED")
            if state in (State.OPTED_OUT, State.HUMAN_TAKEOVER):
                self._state(state)  # record the result, but say nothing
                replies = []
        return replies

    def _waiting_for_tms(self) -> bool:
        return bool(writeback.unfinished(self.session, self.conversation))

    def _opt_out(self) -> list[str]:
        self.context.pop("proposal", None)
        # Stop messaging first; telling the TMS must not be able to delay that.
        self._resolve("OPTED_OUT", State.OPTED_OUT)
        event = latest_ndr(self.session, self.conversation.shipment_id)
        if event and self.conversation.source != "eval":
            self.session.execute(
                insert(OptOut).values(phone_hash=event.phone_hash).on_conflict_do_nothing()
            )
        write = writeback.prepare(self.session, self.conversation, "opt-out", {})
        writeback.send(self.session, self.tms, self.context["awb"], write)
        return [self._say("opted_out")]

    # --- Small helpers ---

    @property
    def context(self) -> dict:
        # Always read through the conversation: every commit reloads it as a new object.
        return self.conversation.context

    @property
    def _language(self) -> str:
        return self.conversation.language

    def _state(self, state: ConversationState) -> None:
        self.conversation.state = state
        self.conversation.attention = None

    def _review(self, reason: str) -> None:
        give_to_desk(self.conversation, reason)

    def _resolve(self, outcome: str, state: ConversationState = State.RESOLVED) -> None:
        self._state(state)
        self.conversation.outcome = outcome
        self.conversation.resolved_at = func.now()

    def _say(self, key: str, **values: str) -> str:
        return say(self._language, key, **values)

    def _collect(self, field: str, key: str, **values: str) -> list[str]:
        self.context["collecting"] = field
        self._state(State.AWAITING_DETAILS)
        return [self._say(key, **values)]

    def _booking_message(self, key: str, booking: dict | None = None) -> str:
        booking = booking or self.context["booked"]
        day = day_name(self._language, date.fromisoformat(booking["date"]))
        return self._say(key, day=day, slot=slot_name(self._language, booking["slot"]))
