"""Background worker: scheduler loop + reconciliation.

Runs embedded in the API process in local mode, or standalone in
production: ``python -m echoself.worker``. Multiple workers are safe —
leasing is a DB compare-and-swap and dispatch is idempotent.
"""

from __future__ import annotations

import asyncio
import logging

from ..config import get_settings
from ..db import session_scope
from ..domain.scheduling import scheduler_tick
from ..observability import configure_logging, log

logger = logging.getLogger("echoself.worker")


def run_one_tick() -> dict[str, str]:
    with session_scope() as session:
        return scheduler_tick(session)


async def worker_loop() -> None:
    settings = get_settings()
    log(logger, logging.INFO, "worker loop starting",
        tick_seconds=settings.scheduler_tick_seconds)
    while True:
        try:
            dispositions = await asyncio.to_thread(run_one_tick)
            if dispositions:
                log(logger, logging.INFO, "tick dispatched", dispositions=dispositions)
        except Exception as exc:
            log(logger, logging.ERROR, "worker tick failed", error=str(exc))
        await asyncio.sleep(settings.scheduler_tick_seconds)


def main() -> None:  # pragma: no cover - standalone entrypoint
    configure_logging(get_settings().log_level)
    from ..db import create_all

    create_all()
    asyncio.run(worker_loop())
