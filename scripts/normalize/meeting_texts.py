"""The person check for clerk-typed meeting titles and locations.

A site walk can carry a private applicant's name or address in a meeting's title or
location. Each distinct value goes through the location prompt, the same check the police
locations use, and only its person flags are kept: `names_person or name_names_person` is
the flag, as in the location eval. The public view publishes a value only when its check
says it names no one. A `human` check is never selected and never written.
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy.orm import Session

from scripts.normalize.checks import Accepted, Checked
from scripts.normalize.fields import Group, Plan, Request
from scripts.normalize.prompts import LocationItem


class MeetingTexts:
    name = "meeting_text"

    def __init__(self, streets: Sequence[str]) -> None:
        self._streets = list(streets)

    def can_call(self) -> bool:
        raise NotImplementedError

    def version(self) -> str:
        raise NotImplementedError

    def plan(self, session: Session, redo: bool) -> Plan:
        raise NotImplementedError

    def request(self, groups: Sequence[Group]) -> Request:
        raise NotImplementedError

    def check(self, answer: Any, sent: Sequence[str]) -> Checked[LocationItem]:
        raise NotImplementedError

    def store(
        self,
        session: Session,
        group: Group,
        accepted: Accepted[Any],
        ai_call_id: str | None,
    ) -> int:
        raise NotImplementedError

    def fail(self, session: Session, group: Group) -> int:
        raise NotImplementedError

    def waiting(self, session: Session) -> int:
        raise NotImplementedError

    def entries(self, session: Session, raws: Sequence[str]) -> int:
        raise NotImplementedError
