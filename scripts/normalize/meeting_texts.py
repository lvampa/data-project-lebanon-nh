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
from scripts.normalize.fields import Group, Plan, Request
from scripts.normalize.prompts import (
    LOCATION_PROMPT_VERSION,
    LocationAnswer,
    LocationItem,
    location_prompt,
)


class MeetingTexts:
    name = "meeting_text"

    def __init__(self, streets: Sequence[str]) -> None:
        self._streets = list(streets)

    def can_call(self) -> bool:
        return bool(self._streets)

    def version(self) -> str:
        return LOCATION_PROMPT_VERSION

    def plan(self, session: Session, redo: bool) -> Plan:
        checks = dict(
            session.execute(
                select(MeetingTextCheck.raw_text, MeetingTextCheck.prompt_version)
            ).all()
        )
        groups = [
            Group((raw,))
            for raw in self._distinct_texts(session)
            if self._needs_check(raw, checks, redo)
        ]
        return Plan(groups, settled=0)

    def _needs_check(self, raw: str, checks: dict[str, str | None], redo: bool) -> bool:
        if raw not in checks:
            return True
        return redo and checks[raw] != self.version()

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
            "names_person": item.names_person or item.name_names_person,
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
        # No row means the value stays unpublished, and the next run asks again.
        return len(group.raws)

    def waiting(self, session: Session) -> int:
        checked = set(session.scalars(select(MeetingTextCheck.raw_text)))
        return sum(raw not in checked for raw in self._distinct_texts(session))

    def entries(self, session: Session, raws: Sequence[str]) -> int:
        return 0
