"""Write-only audit stores that ship records to a log pipeline (SIEM)."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any

from ormai.store.base import AuditStore
from ormai.store.models import AuditRecord

logger = logging.getLogger("ormai.audit.sink")


class LogAuditStore(AuditStore):
    """Emit every audit record as one JSON object through a Python logger."""

    def __init__(self, logger_name: str = "ormai.audit.sink") -> None:
        self._logger = logging.getLogger(logger_name)

    async def store(self, record: AuditRecord) -> None:
        data: dict[str, Any] = record.model_dump()
        data["timestamp"] = record.timestamp.isoformat()
        self._logger.info(json.dumps(data, default=str))

    async def get(self, record_id: str) -> AuditRecord | None:
        raise NotImplementedError("LogAuditStore is write-only; query the primary store")

    async def query(
        self,
        *,
        tenant_id: str | None = None,
        principal_id: str | None = None,
        tool_name: str | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AuditRecord]:
        raise NotImplementedError("LogAuditStore is write-only; query the primary store")

    async def count(
        self,
        *,
        tenant_id: str | None = None,
        principal_id: str | None = None,
        tool_name: str | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
    ) -> int:
        raise NotImplementedError("LogAuditStore is write-only; query the primary store")


class MultiAuditStore(AuditStore):
    """Write to one primary store and any number of additional sinks."""

    def __init__(self, primary: AuditStore, *sinks: AuditStore) -> None:
        self.primary = primary
        self.sinks = sinks

    async def store(self, record: AuditRecord) -> None:
        for store in (self.primary, *self.sinks):
            await store.store(record)

    async def get(self, record_id: str) -> AuditRecord | None:
        return await self.primary.get(record_id)

    async def query(self, **kwargs: Any) -> list[AuditRecord]:
        return await self.primary.query(**kwargs)

    async def count(self, **kwargs: Any) -> int:
        return await self.primary.count(**kwargs)
