from typing import Protocol

from app.domain.enums import JobType
from app.domain.rpa_models import RpaContext
from app.schemas.callbacks import RpaResult


class BaseEpsAdapter(Protocol):
    eps_code: str
    adapter_key: str
    supported_flows: set[JobType]

    async def validate_preconditions(self, context: RpaContext) -> None:
        ...

    async def run(self, context: RpaContext) -> RpaResult:
        ...
