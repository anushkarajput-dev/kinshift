"""A family approves a replacement (spec 014).

With the owner's rule on, a caregiver's yes does not confirm her. The visit is
kept for her, the client's family is asked one question, and only a plain yes
confirms. This file's top half has no database in it: `next_step` takes what
code can see at the moment of a yes and gives one step. The first line that
applies wins, so the order of the lines is the design; change it only with a
test.

A word about words. "Held" already means a chat the owner has taken over
(`gateway.held`). A visit is never held here: it waits for the family, and it
is kept for a caregiver.
"""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from kinshift import cases, events, gateway, jobs, router
from kinshift.cases import Refused
from kinshift.locks import lock_person
from kinshift.templates import render


@dataclass(frozen=True)
class Seen:
    """What code can see when a caregiver's yes has passed today's checks."""

    wait: int | None           # the rule: minutes the family is given, or None for off
    has_family: bool           # the client has a family on record
    after_no_show: bool        # this search began because nobody arrived
    quiet: bool                # it is quiet hours for the agency now
    seconds_to_start: float    # until the visit starts; below zero once it has
    chat_with_owner: bool      # the owner has taken over the family's chat
    already_asked: bool        # the family has another question still open


@dataclass(frozen=True)
class Step:
    kind: str        # "confirm", "ask" or "to_owner"
    why: str | None  # for "confirm": why no family was asked; None with the rule off


# Why a family was not asked, as the step that confirms her says it.
NOT_ASKED = {
    "no_family": "The client has no family on record to ask",
    "no_show": "The family is already waiting, so they were not asked",
    "quiet_hours": "It is night, so the family was not asked",
    "too_soon": "The visit starts too soon to give the family its time to answer",
}

# Why a visit kept for someone went straight to the owner, or went later.
TO_OWNER = {
    "chat_with_owner": "You have taken over the family's chat, so they were not asked",
    "already_asked": "The family is already being asked about another visit",
    "lapsed": "The family has not answered",
    "other_words": "The family wrote something else while being asked",
    "took_over": "You took over the family's chat while they were being asked",
}


def next_step(seen: Seen) -> Step:
    """What a yes that passed today's checks leads to (section 3.2)."""
    # 1. The rule is off: as today, and the step says nothing new.
    if seen.wait is None:
        return Step("confirm", None)
    # 2. Nobody to ask.
    if not seen.has_family:
        return Step("confirm", "no_family")
    # 3. Nobody arrived: the family is already waiting at the door.
    if seen.after_no_show:
        return Step("confirm", "no_show")
    # 4. A question at night is worse than a line at night.
    if seen.quiet:
        return Step("confirm", "quiet_hours")
    # 5. The family's minutes must all fit before the visit starts.
    if seen.seconds_to_start < seen.wait * 60:
        return Step("confirm", "too_soon")
    # 6. The agent may not write to this family now: a person decides.
    if seen.chat_with_owner:
        return Step("to_owner", "chat_with_owner")
    if seen.already_asked:
        return Step("to_owner", "already_asked")
    # 7. Keep the visit for her and ask.
    return Step("ask", None)


# --- keeping a visit (section 3.3) ----------------------------------------------
#
# From here down the database is in it. Every function expects its caller to
# hold the visit's lock, taken after a person's: the one order.

# Why the family is written to when their yes confirms someone. Rule I5 looks
# for it after the confirmation: a family is always told who is coming.
THANKED = "Thanking the family and telling them who is coming"

# Everything this file can say to a client's family (rule I26 reads it).
TO_FAMILY = ("approval_ask", "approval_thanks", "approval_arranging", "approval_cannot_come",
             "approval_no_change")


async def at_a_yes(conn: AsyncConnection, shift: Any) -> Step:
    """The step for a yes that has passed today's checks, from one reading of
    the rules: the visit's own (`shift.rules`). With the rule off nothing more
    is read at all."""
    rules, family = shift.rules, shift.family_id
    chat_with_owner = already_asked = False
    if rules.family_approval is not None and family is not None:
        chat_with_owner = await gateway.held(conn, family)
        already_asked = (await conn.execute(
            text("SELECT EXISTS (SELECT 1 FROM approvals WHERE family_id = :f "
                 "AND state = 'asked')"), {"f": family})).scalar_one()
    return next_step(Seen(
        wait=rules.family_approval, has_family=family is not None,
        after_no_show=shift.opened_because == "no_show",
        quiet=rules.quiet(shift.now.astimezone(shift.zone).hour),
        seconds_to_start=(shift.starts_at - shift.now).total_seconds(),
        chat_with_owner=chat_with_owner, already_asked=already_asked))


async def keep(conn: AsyncConnection, tenant_id: UUID, shift: Any, offer_id: UUID,
               caregiver_id: UUID, step: Step, tell) -> None:
    """Keep the visit for this caregiver, and ask the family or hand the wait
    to the owner. `tell(sentence, reason, **blanks)` says a fixed sentence to
    her. The caller holds her lock and then the visit's, and has checked that
    the visit is being searched for and her offer is open."""
    from kinshift import shift_monitor

    minutes = shift.rules.family_approval
    wait = None
    if step.kind == "ask":
        # "One question at a time for a family" is the database's own rule.
        # Two visits of one family kept at the same moment hold two different
        # locks and cannot see each other: the second waits here for the
        # first to be saved, is refused, and goes to the owner unasked.
        wait = (await conn.execute(
            text(
                """
                INSERT INTO approvals (tenant_id, shift_id, offer_id, caregiver_id, family_id,
                                       state, minutes, began_at, due_at)
                VALUES (:t, :s, :o, :p, :f, 'asked', :minutes, tenant_now(:t),
                        tenant_now(:t) + make_interval(mins => :minutes))
                ON CONFLICT (family_id) WHERE state = 'asked' DO NOTHING
                RETURNING id, due_at
                """
            ),
            {"t": tenant_id, "s": shift.id, "o": offer_id, "p": caregiver_id,
             "f": shift.family_id, "minutes": minutes})).first()
        if wait is None:
            step = Step("to_owner", "already_asked")
    if wait is None:
        wait = (await conn.execute(
            text(
                """
                INSERT INTO approvals (tenant_id, shift_id, offer_id, caregiver_id, family_id,
                                       state, why, began_at)
                VALUES (:t, :s, :o, :p, :f, 'with_owner', :why, tenant_now(:t))
                RETURNING id, due_at
                """
            ),
            {"t": tenant_id, "s": shift.id, "o": offer_id, "p": caregiver_id,
             "f": shift.family_id, "why": step.why})).one()
    asked = step.kind == "ask"

    # The visit has no caregiver on its row and its booking number stays: it
    # has been given to nobody, so it gets none of a confirmed visit's timers.
    await conn.execute(text("UPDATE shifts SET status = 'awaiting_family' WHERE id = :s"),
                       {"s": shift.id})
    await conn.execute(
        text("UPDATE offers SET status = 'kept', said_yes_at = tenant_now(:t) WHERE id = :o"),
        {"t": tenant_id, "o": offer_id})
    name = await shift_monitor._name(conn, caregiver_id)
    when = router.when(shift.starts_at, shift.zone)
    question = None
    if asked:
        await tell("approval_wait", "Asking them to wait while the family is asked",
                   name=name, when=when, minutes=str(minutes))
        question = await gateway.notify(
            conn, tenant_id, shift.family_id,
            render("approval_ask", await shift_monitor._language(conn, shift.family_id),
                   caregiver=name, client=shift.client_name, when=when),
            reason="Asking the family about the replacement", shift_id=shift.id)
        # Two steps are tied together by an id: the wait names its question.
        await conn.execute(
            text("UPDATE approvals SET question_message_id = :m WHERE id = :a"),
            {"m": question, "a": wait.id})
        await jobs.enqueue(conn, tenant_id, "approval_due", {"approval_id": str(wait.id)},
                           delay_seconds=minutes * 60)
        # A simulated family decides now whether it will answer, and how.
        from kinshift import sim_approvals

        await sim_approvals.on_asked(conn, tenant_id, shift.family_id, shift.id)
    else:
        await tell("approval_with_coordinator", "Telling them the coordinator will confirm",
                   name=name, when=when)
    await events.record(
        conn, tenant_id, "shift.awaiting_family", subject_type="shift",
        subject_id=str(shift.id),
        reason="Said yes first. The visit is kept for them while the family is asked" if asked
        else f"Said yes first. The visit is kept for them. {TO_OWNER[step.why]}",
        data={"caregiver_id": str(caregiver_id), "offer_id": str(offer_id),
              "approval_id": str(wait.id), "family_id": str(shift.family_id),
              "asked": asked, "minutes": minutes if asked else None,
              "due_at": wait.due_at.isoformat() if asked else None,
              "message_id": question, **shift.rules.stamp_at(shift.now)})
    if not asked:
        await _to_owner(conn, tenant_id, shift, wait.id, offer_id, caregiver_id, step.why)
    # A simulated caregiver decides now whether they will back out.
    from kinshift import sim_approvals as simulated

    await simulated.on_kept(conn, tenant_id, caregiver_id, shift.id, offer_id)


async def _to_owner(conn: AsyncConnection, tenant_id: UUID, shift: Any, wait_id: UUID,
                    offer_id: UUID, caregiver_id: UUID, why: str, *,
                    words: list[str] | None = None, by: UUID | None = None,
                    step: str = "approval.to_owner") -> UUID:
    """The wait is the owner's now: a case of its own kind, opened in the same
    transaction as what caused it, with the reason in a sentence and the
    family's words (`by` them) if there were any."""
    reason = TO_OWNER[why]
    case_id = await cases.open_for_approval(conn, tenant_id, shift.id, offer_id, caregiver_id,
                                            reason, words or [], by)
    await conn.execute(
        text("UPDATE approvals SET state = 'with_owner', why = :why, case_id = :c "
             "WHERE id = :a"),
        {"why": why, "c": case_id, "a": wait_id})
    await events.record(
        conn, tenant_id, step, subject_type="shift", subject_id=str(shift.id), reason=reason,
        data={"approval_id": str(wait_id), "shift_id": str(shift.id),
              "caregiver_id": str(caregiver_id), "offer_id": str(offer_id),
              "case_id": str(case_id), "why": why})
    return case_id


# --- the family's answer (section 3.4) ---------------------------------------------


@dataclass(frozen=True)
class Asking:
    """A question about a replacement that is the last thing we said to a
    family, as their move sees it."""

    id: UUID
    shift_id: UUID
    state: str  # "asked", or "with_owner" once its time was up
    # It went, and what is being read was written after it. Both by message
    # id, never by a time.
    answerable: bool = False


async def question_for(conn: AsyncConnection, family_id: UUID,
                       newest: int | None = None) -> Asking | None:
    """The question this family could be answering: the unsettled one that is
    the last thing we said to them, if there is one. `newest` is the id of
    the newest message being read: words written before the question was
    asked never answer it. Read with no lock; what is done with it is looked
    at again under the visit's."""
    rows = (await conn.execute(
        text("SELECT a.id, a.shift_id, a.state, a.question_message_id, m.status "
             "FROM approvals a JOIN messages m ON m.id = a.question_message_id "
             "WHERE a.family_id = :f AND a.state IN ('asked', 'with_owner')"),
        {"f": family_id})).all()
    if not rows:
        return None
    latest = (await conn.execute(
        text("SELECT max(m.id) FROM messages m JOIN conversations c "
             "ON c.id = m.conversation_id WHERE c.person_id = :f "
             "AND m.direction = 'out' AND m.status NOT IN ('cancelled', 'failed')"),
        {"f": family_id})).scalar_one()
    for row in rows:
        if row.question_message_id == latest:
            return Asking(row.id, row.shift_id, row.state,
                          answerable=row.status == "sent"
                          and (newest is None or newest > latest))
    return None


async def asked_of(conn: AsyncConnection, family_id: UUID):
    """The wait this family is being asked about, if there is one: at most
    one, by the database's own rule."""
    return (await conn.execute(
        text("SELECT id, shift_id, offer_id, caregiver_id FROM approvals "
             "WHERE family_id = :f AND state = 'asked'"), {"f": family_id})).first()


async def _open(conn: AsyncConnection, wait_id: UUID):
    """The wait's own row, locked. The caller holds the visit's lock, under
    which every wait of that visit is changed."""
    return (await conn.execute(
        text("SELECT id, shift_id, offer_id, caregiver_id, family_id, state, case_id "
             "FROM approvals WHERE id = :a FOR UPDATE"), {"a": wait_id})).one()


async def _end(conn: AsyncConnection, tenant_id: UUID, wait, state: str, outcome: str,
               message_ids: list[int] | None = None) -> None:
    """A wait ends, once and in one way. Its case, if the owner had one, is
    closed with how it ended."""
    await conn.execute(
        text("UPDATE approvals SET state = :state, ended_at = tenant_now(:t), "
             "answer_message_ids = :ids WHERE id = :a"),
        {"state": state, "t": tenant_id, "ids": list(message_ids or ()), "a": wait.id})
    if wait.case_id is not None:
        await cases.close(conn, tenant_id, wait.case_id, outcome)


async def approved(conn: AsyncConnection, tenant_id: UUID, shift: Any, asking: Asking,
                   message_ids: list[int], say) -> None:
    """The family said yes: she is confirmed as a yes confirms with the rule
    off. The caller holds the family's lock and then the visit's, and has
    looked at the question again under them. Her own lock is not needed: from
    the moment the visit was kept for her she has counted as booked for it."""
    from kinshift import shift_monitor

    wait = await _open(conn, asking.id)
    asked_because = (await conn.execute(
        text("UPDATE offers SET status = 'accepted', closed_at = tenant_now(:t) "
             "WHERE id = :o RETURNING reason"),
        {"t": tenant_id, "o": wait.offer_id})).scalar_one()
    await conn.execute(
        text("UPDATE shifts SET status = 'confirmed', caregiver_id = :p, "
             "confirmed_at = tenant_now(:t), checked_in_at = NULL, booking = booking + 1 "
             "WHERE id = :s"),
        {"p": wait.caregiver_id, "s": shift.id, "t": tenant_id})
    await shift_monitor.schedule_shift_timers(conn, tenant_id, shift.id, reminders=False)
    await _end(conn, tenant_id, wait, "approved", "The family said yes", message_ids)
    await _answered(conn, tenant_id, wait, "yes", message_ids)
    name = await shift_monitor._name(conn, wait.caregiver_id)
    when = router.when(shift.starts_at, shift.zone)
    await events.record(
        conn, tenant_id, "shift.confirmed", subject_type="shift", subject_id=str(shift.id),
        reason=f"The family said yes. Asked because: {asked_because}",
        data={"caregiver_id": str(wait.caregiver_id), "offer_id": str(wait.offer_id),
              "approval_id": str(wait.id), "by": "family"})
    await gateway.notify(
        conn, tenant_id, wait.caregiver_id,
        render("confirmed", await shift_monitor._language(conn, wait.caregiver_id),
               name=name, when=when, client=shift.client_name, area=shift.area),
        reason="Confirming the shift")
    await shift_monitor._close_other_offers(conn, tenant_id, shift.id, "withdrawn", "filled",
                                            "The shift was filled by someone else")
    await say("approval_thanks", THANKED, shift_id=shift.id, caregiver=name, when=when)
    await shift_monitor._settle_conditions(conn, tenant_id, shift.id, "filled",
                                           "Someone else was confirmed first")


async def refused(conn: AsyncConnection, tenant_id: UUID, shift: Any, asking: Asking,
                  message_ids: list[int], say) -> None:
    """The family said no: she is let go with a fixed sentence and none of
    their words, and the same search carries on. The no is for this visit
    only (R95): it is her offer for it that says so, and nothing about her."""
    from kinshift import shift_monitor

    wait = await _open(conn, asking.id)
    await conn.execute(
        text("UPDATE offers SET status = 'refused', closed_at = tenant_now(:t) WHERE id = :o"),
        {"t": tenant_id, "o": wait.offer_id})
    await _end(conn, tenant_id, wait, "refused", "The family said no", message_ids)
    await _answered(conn, tenant_id, wait, "no", message_ids)
    when = router.when(shift.starts_at, shift.zone)
    await gateway.notify(
        conn, tenant_id, wait.caregiver_id,
        render("approval_not_this_time",
               await shift_monitor._language(conn, wait.caregiver_id),
               name=await shift_monitor._name(conn, wait.caregiver_id), when=when),
        reason="Telling them the family asked for someone else")
    await say("approval_arranging", "Telling the family that someone else is being arranged",
              shift_id=shift.id, when=when)
    await release(conn, tenant_id, shift)


async def _answered(conn: AsyncConnection, tenant_id: UUID, wait, answer: str,
                    message_ids: list[int]) -> None:
    await events.record(
        conn, tenant_id, "approval.answered", subject_type="shift",
        subject_id=str(wait.shift_id),
        reason=f"The family said {answer} to the replacement",
        data={"approval_id": str(wait.id), "shift_id": str(wait.shift_id),
              "caregiver_id": str(wait.caregiver_id), "offer_id": str(wait.offer_id),
              "family_id": str(wait.family_id), "answer": answer,
              "message_ids": list(message_ids),
              "case_id": str(wait.case_id) if wait.case_id else None})


async def other_words(conn: AsyncConnection, tenant_id: UUID, shift: Any, wait,
                      family_id: UUID, words: list[str]) -> UUID:
    """The family wrote something that is not an answer and that a person
    must read: the wait is the owner's at once, with their words whole on its
    case, and she is told who will confirm. `wait` is `asked_of`, read again
    under the visit's lock."""
    return await _hand_to_owner(conn, tenant_id, shift, wait, "other_words",
                                words=words, by=family_id)


async def _hand_to_owner(conn: AsyncConnection, tenant_id: UUID, shift: Any, wait, why: str,
                         *, words: list[str] | None = None, by: UUID | None = None,
                         step: str = "approval.to_owner") -> UUID:
    """A wait that was the family's to answer becomes the owner's, and the
    caregiver is told one line: the coordinator will confirm with you."""
    from kinshift import shift_monitor

    case_id = await _to_owner(conn, tenant_id, shift, wait.id, wait.offer_id,
                              wait.caregiver_id, why, words=words, by=by, step=step)
    await gateway.notify(
        conn, tenant_id, wait.caregiver_id,
        render("approval_lapsed", await shift_monitor._language(conn, wait.caregiver_id),
               name=await shift_monitor._name(conn, wait.caregiver_id),
               when=router.when(shift.starts_at, shift.zone)),
        reason="Telling them the coordinator will confirm")
    return case_id


# --- no answer in time, and the owner (section 3.5) ----------------------------------


async def due(conn: AsyncConnection, tenant_id: UUID, wait_id: UUID) -> None:
    """The family's time is up. A timer belongs to one wait: it carries the
    wait's id and does nothing unless that wait is still unanswered. The
    agent never confirms anyone over a family's silence: the wait is the
    owner's, and the family is sent nothing more."""
    from kinshift import shift_monitor

    found = (await conn.execute(text("SELECT shift_id FROM approvals WHERE id = :a"),
                                {"a": wait_id})).first()
    if found is None:
        return
    shift = await shift_monitor.lock_shift(conn, found.shift_id)
    wait = await _open(conn, wait_id)
    if wait.state != "asked":
        return
    await _hand_to_owner(conn, tenant_id, shift, wait, "lapsed", step="approval.lapsed")


async def took_over(conn: AsyncConnection, tenant_id: UUID, family_id: UUID) -> None:
    """The owner took this family's chat over while they were being asked:
    the agent will read no answer of theirs, so the wait is the owner's now.
    The caller holds the family's lock; the visit's is taken here, after it."""
    from kinshift import shift_monitor

    pending = await asked_of(conn, family_id)
    if pending is None:
        return
    shift = await shift_monitor.lock_shift(conn, pending.shift_id)
    pending = await asked_of(conn, family_id)
    if pending is None or pending.shift_id != shift.id:
        return
    await _hand_to_owner(conn, tenant_id, shift, pending, "took_over")


async def _owners(conn: AsyncConnection, case_id: UUID):
    """The wait behind the owner's case, locked, or a refusal in a sentence.
    This is the guard: the screen's list of actions was only a courtesy."""
    wait = (await conn.execute(
        text("SELECT id, shift_id, offer_id, caregiver_id, family_id, state, case_id "
             "FROM approvals WHERE case_id = :c FOR UPDATE"), {"c": case_id})).first()
    if wait is None or wait.state != "with_owner":
        raise Refused("This visit is no longer waiting for you: the wait for the family "
                      "has ended since you looked.")
    return wait


async def owner_confirms(conn: AsyncConnection, tenant_id: UUID, shift: Any,
                         case_id: UUID) -> None:
    """The owner confirms the caregiver the visit is kept for, as when they
    put someone on a visit by hand. The caller holds her lock, then the
    visit's, and has seen the case open."""
    from kinshift import shift_monitor

    wait = await _owners(conn, case_id)
    name = await shift_monitor.put_on_shift(conn, tenant_id, shift, wait.caregiver_id,
                                            kept=wait)
    await _end(conn, tenant_id, wait, "confirmed", f"The owner confirmed {name}")


async def owner_lets_go(conn: AsyncConnection, tenant_id: UUID, shift: Any,
                        case_id: UUID) -> None:
    """The owner lets her go: she is told, and the same search carries on.
    Allowed after the visit's time too, which is how an old wait leaves the
    owner's list."""
    from kinshift import shift_monitor

    wait = await _owners(conn, case_id)
    name = await shift_monitor._name(conn, wait.caregiver_id)
    await events.record(
        conn, tenant_id, "owner.let_go", subject_type="shift", subject_id=str(shift.id),
        reason="The owner let the caregiver go; the family had not settled it",
        data={"caregiver_id": str(wait.caregiver_id), "name": name,
              "offer_id": str(wait.offer_id), "approval_id": str(wait.id)})
    await conn.execute(
        text("UPDATE offers SET status = 'let_go', closed_at = tenant_now(:t) WHERE id = :o"),
        {"t": tenant_id, "o": wait.offer_id})
    await _end(conn, tenant_id, wait, "let_go", f"The owner let {name} go")
    await gateway.notify(
        conn, tenant_id, wait.caregiver_id,
        render("approval_let_go", await shift_monitor._language(conn, wait.caregiver_id),
               name=name, when=router.when(shift.starts_at, shift.zone)),
        reason="Telling them they are not needed for this visit")
    await release(conn, tenant_id, shift)


# --- others who say yes meanwhile (section 3.6) --------------------------------------


async def anyone_in_line(conn: AsyncConnection, shift_id: UUID) -> bool:
    return (await conn.execute(
        text("SELECT EXISTS (SELECT 1 FROM offers WHERE shift_id = :s "
             "AND status = 'in_line')"), {"s": shift_id})).scalar_one()


async def joins_the_line(conn: AsyncConnection, tenant_id: UUID, shift: Any, offer_id: UUID,
                         caregiver_id: UUID, tell) -> None:
    """A yes while the family is asked about someone else: not "already
    filled", but a place in line, in the order the yeses came. The caller
    holds this caregiver's lock and the visit's."""
    from kinshift import shift_monitor

    await conn.execute(
        text("UPDATE offers SET status = 'in_line', said_yes_at = tenant_now(:t) "
             "WHERE id = :o"), {"t": tenant_id, "o": offer_id})
    await events.record(
        conn, tenant_id, "offer.in_line", subject_type="offer", subject_id=str(offer_id),
        reason="Said yes while the family was being asked about someone else",
        data={"shift_id": str(shift.id), "caregiver_id": str(caregiver_id)})
    await tell("approval_in_line", "Telling them someone said yes just before them",
               name=await shift_monitor._name(conn, caregiver_id),
               when=router.when(shift.starts_at, shift.zone))


async def about_a_yes(conn: AsyncConnection, tenant_id: UUID, item: Any, person_id: UUID,
                      intent: str, reply) -> bool:
    """A caregiver wrote about a visit they said yes to and are waiting to
    hear about. "I cannot come" takes them off it; anything else is answered
    with "we are still waiting". False if their yes has been settled since
    the messages were read: the reply is then about a shift like any other.
    The caller holds the person's lock; the visit's is taken here."""
    from kinshift import shift_monitor

    shift = await shift_monitor.lock_shift(conn, item.shift_id)
    status = (await conn.execute(text("SELECT status FROM offers WHERE id = :o"),
                                 {"o": item.offer_id})).scalar_one()
    if status not in ("kept", "in_line"):
        return False
    when = router.when(shift.starts_at, shift.zone)
    if intent != "cancel":
        await reply("approval_still_waiting", "Still waiting for the family's answer",
                    when=when)
    elif status == "kept":
        await backs_out(conn, tenant_id, shift, person_id, reply)
    else:
        await conn.execute(
            text("UPDATE offers SET status = 'declined', closed_at = tenant_now(:t) "
                 "WHERE id = :o"), {"t": tenant_id, "o": item.offer_id})
        await events.record(
            conn, tenant_id, "offer.declined", subject_type="offer",
            subject_id=str(item.offer_id),
            reason="Said yes, then said they cannot come while waiting in line",
            data={"shift_id": str(shift.id), "caregiver_id": str(person_id)})
        await reply("cancel_acknowledged", "Acknowledging that they cannot come",
                    name=await shift_monitor._name(conn, person_id), when=when)
    return True


async def next_in_line(conn: AsyncConnection, tenant_id: UUID, shift_id: UUID) -> None:
    """A wait ended with nobody confirmed. The first yes in line is looked at
    again, in this transaction of its own, under that caregiver's lock and
    then the visit's, and gets what a fresh yes gets: the visit kept and the
    family asked, or a confirmation. If they can no longer take it they are
    told and the next is looked at; an empty line gives the search back."""
    from kinshift import shift_monitor

    first = (await conn.execute(
        text(
            # The order of the line: when each said yes, then what a seed
            # fixes for two who said it at the same moment.
            "SELECT o.id, o.caregiver_id FROM offers o JOIN people p ON p.id = o.caregiver_id "
            "WHERE o.shift_id = :s AND o.status = 'in_line' "
            "ORDER BY o.said_yes_at, p.phone, o.id LIMIT 1"),
        {"s": shift_id})).first()
    if first is None:
        await _after_the_line(conn, tenant_id, shift_id)
        return
    await lock_person(conn, first.caregiver_id)
    shift = await shift_monitor.lock_shift(conn, shift_id)
    offer = (await conn.execute(text("SELECT status, reason FROM offers WHERE id = :o"),
                                {"o": first.id})).one()
    if shift.status != "searching":
        # Given back, handed over or filled since: whoever did that told the
        # line with everyone else.
        return
    if offer.status != "in_line":
        # They left the line between the look and the lock: the next one.
        await _look_at_the_line(conn, tenant_id, shift_id)
        return
    language = await shift_monitor._language(conn, first.caregiver_id)

    async def tell(template: str, reason: str, **values: str) -> None:
        await gateway.notify(conn, tenant_id, first.caregiver_id,
                             render(template, language, **values), reason=reason)

    if await shift_monitor.cannot_take(conn, tenant_id, shift, first.id, first.caregiver_id,
                                       tell):
        await _look_at_the_line(conn, tenant_id, shift_id)
        return
    step = await at_a_yes(conn, shift)
    if step.kind == "confirm":
        await shift_monitor.confirm_yes(conn, tenant_id, shift, first.id, first.caregiver_id,
                                        offer.reason, step, tell)
    else:
        await keep(conn, tenant_id, shift, first.id, first.caregiver_id, step, tell)


async def _look_at_the_line(conn: AsyncConnection, tenant_id: UUID, shift_id: UUID) -> None:
    await jobs.enqueue(conn, tenant_id, "approval_line", {"shift_id": str(shift_id)})


# --- what else ends a wait (section 3.8) ---------------------------------------------


async def _unsettled(conn: AsyncConnection, shift_id: UUID):
    """The visit's wait that has not ended, locked: at most one, by the
    database's own rule. The caller holds the visit's lock."""
    return (await conn.execute(
        text("SELECT id, shift_id, offer_id, caregiver_id, family_id, state, case_id, "
             "question_message_id FROM approvals WHERE shift_id = :s "
             "AND state IN ('asked', 'with_owner') FOR UPDATE"), {"s": shift_id})).first()


async def backs_out(conn: AsyncConnection, tenant_id: UUID, shift: Any, caregiver_id: UUID,
                    reply) -> None:
    """The caregiver the visit is kept for says they cannot come after all.
    The wait ends, a family that was asked is told one line, and the same
    search carries on. They are not asked again for this visit."""
    from kinshift import shift_monitor

    wait = await _unsettled(conn, shift.id)
    if wait is None or wait.caregiver_id != caregiver_id:
        return
    name = await shift_monitor._name(conn, caregiver_id)
    when = router.when(shift.starts_at, shift.zone)
    await conn.execute(
        text("UPDATE offers SET status = 'declined', closed_at = tenant_now(:t) WHERE id = :o"),
        {"t": tenant_id, "o": wait.offer_id})
    await _end(conn, tenant_id, wait, "withdrawn", f"{name} said they can no longer come")
    await events.record(
        conn, tenant_id, "approval.withdrawn", subject_type="shift", subject_id=str(shift.id),
        reason="The caregiver the visit was kept for said they cannot come",
        data={"approval_id": str(wait.id), "shift_id": str(shift.id),
              "caregiver_id": str(caregiver_id), "offer_id": str(wait.offer_id)})
    await reply("cancel_acknowledged", "Acknowledging that they cannot come",
                name=name, when=when)
    if wait.question_message_id is not None:
        # Only a family that was asked: one that never was has nothing to
        # stop waiting for.
        await gateway.notify(
            conn, tenant_id, wait.family_id,
            render("approval_cannot_come", await shift_monitor._language(conn, wait.family_id),
                   caregiver=name, when=when),
            reason="Telling the family the caregiver they were asked about cannot come",
            shift_id=shift.id)
    await release(conn, tenant_id, shift)


async def reclaimed(conn: AsyncConnection, tenant_id: UUID, shift: Any):
    """The booked caregiver turned up before anyone was confirmed: the wait
    ends. Returns the wait that ended, or None if the visit had none; the
    caller's step names it, tells the family if they had been asked, and
    tells the caregiver the visit was kept for, with the line."""
    wait = await _unsettled(conn, shift.id)
    if wait is not None:
        await _end(conn, tenant_id, wait, "reclaimed",
                   "The booked caregiver is coming after all")
    return wait


# --- the search around a wait (section 3.7) ------------------------------------------


async def release(conn: AsyncConnection, tenant_id: UUID, shift: Any) -> None:
    """A wait has ended without a confirmation: the visit is being searched
    for again, in the same search. Anyone in line is looked at first, each in
    a transaction of their own; with nobody in line the search is given back
    at once. The caller holds the visit's lock."""
    from kinshift import shift_monitor

    await conn.execute(text("UPDATE shifts SET status = 'searching' WHERE id = :s"),
                       {"s": shift.id})
    if shift.ends_at <= shift.now:
        # Nobody is given a visit whose time is over. It goes to the owner,
        # who closes it; anyone in line is told it is no longer needed.
        await shift_monitor.escalate(
            conn, tenant_id, shift.id,
            "The visit's time was over before anyone was confirmed for it")
    elif await anyone_in_line(conn, shift.id):
        await _look_at_the_line(conn, tenant_id, shift.id)
    else:
        await _after_the_line(conn, tenant_id, shift.id)


async def _after_the_line(conn: AsyncConnection, tenant_id: UUID, shift_id: UUID) -> None:
    """Nobody in line took the visit. In order: if the search's time ran out
    during the wait it goes to the owner as it does at the deadline, and the
    reason says both; a wave that fell due is sent now, and the wait before
    the next starts now; and if nobody is left to ask and nobody is thinking
    it goes to the owner as it does today."""
    from kinshift import shift_monitor

    shift = await shift_monitor.lock_shift(conn, shift_id)
    if shift.status != "searching":
        return
    if shift.search_deadline is not None and shift.search_deadline <= shift.now:
        await shift_monitor.escalate(
            conn, tenant_id, shift_id,
            "Nobody accepted before the deadline: the family was asked about a "
            "replacement, who was not confirmed")
    elif shift.wave_due:
        await conn.execute(text("UPDATE shifts SET wave_due = false WHERE id = :s"),
                           {"s": shift_id})
        await shift_monitor.send_wave(conn, tenant_id, shift_id)
    else:
        await shift_monitor._escalate_if_exhausted(conn, tenant_id, shift_id)
