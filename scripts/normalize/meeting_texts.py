"""The person check for clerk-typed meeting titles and locations.

A site walk can carry a private applicant's name or address in a meeting's title or
location. Each distinct value goes through the location prompt, the same check the police
locations use, and only its person flags are kept: `names_person or name_names_person` is
the flag, as in the location eval. The public view publishes a value only when its check
says it names no one. A `human` check is never selected and never written.
"""

from collections.abc import Sequence
from typing import Any

from postgres import utc_now
from postgres.models.meeting import Meeting, MeetingTextCheck
from sqlalchemy import select, union
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from scripts.normalize.checks import Accepted, Checked, check_locations
from scripts.normalize.fields import MAX_ATTEMPTS, Group, Plan, Request
from scripts.normalize.prompts import (
    LOCATION_PROMPT_VERSION,
    LocationAnswer,
    LocationItem,
    location_prompt,
)


def _is_failure(check: MeetingTextCheck) -> bool:
    """A row written when the model could not answer, not an answer."""
    return check.prompt_version is None and check.source == "ai"


class MeetingTexts:
    name = "meeting_text"

    def __init__(self, streets: Sequence[str]) -> None:
        self._streets = list(streets)

    def can_call(self) -> bool:
        return bool(self._streets)

    def version(self) -> str:
        return LOCATION_PROMPT_VERSION

    def plan(self, session: Session, redo: bool) -> Plan:
        checks = {
            check.raw_text: check for check in session.scalars(select(MeetingTextCheck))
        }
        groups = [
            Group((raw,))
            for raw in self._distinct_texts(session)
            if self._needs_check(checks.get(raw), redo)
        ]
        return Plan(groups, settled=0)

    def _needs_check(self, check: MeetingTextCheck | None, redo: bool) -> bool:
        if check is None:
            return True
        if check.source == "human":
            return False
        if _is_failure(check):
            return check.failed_attempts < MAX_ATTEMPTS
        return redo and check.prompt_version != self.version()

    @staticmethod
    def _distinct_texts(session: Session) -> list[str]:
        texts = union(
            select(Meeting.title).where(Meeting.title.is_not(None)),
            select(Meeting.location).where(Meeting.location.is_not(None)),
        )
        return sorted(text for text in session.scalars(texts) if text is not None)

    def request(self, groups: Sequence[Group]) -> Request:
        sent = [group.sent for group in groups]
        return Request(
            location_prompt(sent, self._streets, []),
            LocationAnswer.model_json_schema(),
            sent,
        )

    def check(self, answer: Any, sent: Sequence[str]) -> Checked[LocationItem]:
        return check_locations(answer, sent, self._streets)

    def store(
        self,
        session: Session,
        group: Group,
        accepted: Accepted[Any],
        ai_call_id: str | None,
    ) -> int:
        item: LocationItem = accepted.item
        values = {
            # Only the person flags are kept; the normalized address is not used.
            # An answer the model was unsure of stays hidden until a person clears it.
            # The check's needs_review also covers a street off the parcel list, which
            # is about the address, not a person, so it is not used here.
            "names_person": item.names_person or item.name_names_person or item.unsure,
            "failed_attempts": 0,
            "source": "ai",
            "prompt_version": self.version(),
            "ai_call_id": ai_call_id,
            "checked_at": utc_now(),
        }
        statement = insert(MeetingTextCheck).values(raw_text=group.sent, **values)
        session.execute(
            statement.on_conflict_do_update(
                index_elements=["raw_text"],
                set_=values,
                where=MeetingTextCheck.source != "human",
            )
        )
        return 1

    def fail(self, session: Session, group: Group) -> int:
        # A value that cannot be answered stays hidden, and is asked again until the
        # attempts run out.
        now = utc_now()
        statement = insert(MeetingTextCheck).values(
            raw_text=group.sent,
            names_person=True,
            source="ai",
            failed_attempts=1,
            checked_at=now,
        )
        session.execute(
            statement.on_conflict_do_update(
                index_elements=["raw_text"],
                set_={
                    "failed_attempts": MeetingTextCheck.failed_attempts + 1,
                    "checked_at": now,
                },
                where=MeetingTextCheck.prompt_version.is_(None)
                & (MeetingTextCheck.source != "human"),
            )
        )
        return len(group.raws)

    def waiting(self, session: Session) -> int:
        checks = {
            check.raw_text: check for check in session.scalars(select(MeetingTextCheck))
        }
        return sum(
            self._needs_check(checks.get(raw), redo=False)
            for raw in self._distinct_texts(session)
        )

    def entries(self, session: Session, raws: Sequence[str]) -> int:
        return 0
