"""Background Daemon Scheduler (APScheduler): source polling, due publish dispatch, 6h patrol, 00:00 reset, 24h/7d metrics."""
from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select, update

from ..database import get_session_factory
from ..models import Account, Pipeline, PublishJob, Source, Workspace, utcnow
from .growth_engine import collect_publish_metrics, execute_pipeline_run
from .ingestion import poll_source
from .publish_scheduler import execute_publish_job, patrol_account_sessions


class BackgroundRunner:
    def __init__(self) -> None:
        self.scheduler = AsyncIOScheduler(timezone="UTC")
        self.started = False
        self.stats: dict[str, Any] = {
            "source_polls": 0,
            "due_jobs_dispatched": 0,
            "session_patrols": 0,
            "daily_resets": 0,
            "metrics_backflows": 0,
        }

    def start(self) -> None:
        if self.started:
            return
        self.scheduler.add_job(self.tick_poll_sources, "interval", minutes=5, id="poll_sources", replace_existing=True)
        self.scheduler.add_job(self.tick_dispatch_due_jobs, "interval", seconds=30, id="dispatch_due_jobs", replace_existing=True)
        self.scheduler.add_job(self.tick_patrol_sessions, "interval", hours=6, id="patrol_sessions", replace_existing=True)
        self.scheduler.add_job(self.tick_daily_reset, "cron", hour=0, minute=0, id="daily_reset", replace_existing=True)
        self.scheduler.add_job(self.tick_collect_metrics, "interval", hours=1, id="collect_metrics", replace_existing=True)
        self.scheduler.add_job(self.tick_run_pipelines, "interval", minutes=30, id="run_pipelines", replace_existing=True)
        self.scheduler.start()
        self.started = True

    def stop(self) -> None:
        if self.started:
            self.scheduler.shutdown(wait=False)
            self.started = False

    async def tick_poll_sources(self) -> int:
        factory = get_session_factory()
        polled = 0
        async with factory() as db:
            res = await db.execute(select(Source).where(Source.enabled.is_(True)))
            now = utcnow()
            due_sources = []
            for s in res.scalars().all():
                if not s.last_polled_at:
                    due_sources.append(s)
                else:
                    lp = s.last_polled_at
                    if lp.tzinfo is None:
                        from datetime import timezone

                        lp = lp.replace(tzinfo=timezone.utc)
                    if (now - lp) >= timedelta(minutes=max(1, s.poll_interval_minutes)):
                        due_sources.append(s)
            for s in due_sources:
                await poll_source(db, s)
                polled += 1
            await db.commit()
        self.stats["source_polls"] += polled
        return polled

    async def tick_dispatch_due_jobs(self) -> int:
        factory = get_session_factory()
        dispatched = 0
        async with factory() as db:
            now = utcnow()
            res = await db.execute(
                select(PublishJob).where(
                    PublishJob.status.in_(["pending", "queued"]),
                    PublishJob.scheduled_at <= now,
                )
            )
            jobs = list(res.scalars().all())
            for job in jobs:
                await execute_publish_job(db, job)
                dispatched += 1
            await db.commit()
        self.stats["due_jobs_dispatched"] += dispatched
        return dispatched

    async def tick_patrol_sessions(self) -> int:
        factory = get_session_factory()
        async with factory() as db:
            reports = await patrol_account_sessions(db)
            await db.commit()
        self.stats["session_patrols"] += 1
        return len(reports)

    async def tick_daily_reset(self) -> int:
        """Reset published_today = 0 for all accounts daily at 00:00 UTC."""
        factory = get_session_factory()
        async with factory() as db:
            res = await db.execute(update(Account).values(published_today=0))
            await db.commit()
            count = res.rowcount or 0
        self.stats["daily_resets"] += 1
        return count

    async def tick_collect_metrics(self) -> int:
        factory = get_session_factory()
        total = 0
        async with factory() as db:
            ws_res = await db.execute(select(Workspace))
            for ws in ws_res.scalars().all():
                snaps = await collect_publish_metrics(db, ws.id, horizon="24h")
                total += len(snaps)
            await db.commit()
        self.stats["metrics_backflows"] += total
        return total

    async def tick_run_pipelines(self) -> int:
        factory = get_session_factory()
        ran = 0
        async with factory() as db:
            res = await db.execute(select(Pipeline).where(Pipeline.enabled.is_(True)))
            now = utcnow()
            for pip in res.scalars().all():
                if pip.last_run_at:
                    lr = pip.last_run_at
                    if lr.tzinfo is None:
                        from datetime import timezone

                        lr = lr.replace(tzinfo=timezone.utc)
                    if (now - lr) < timedelta(hours=2):
                        continue
                try:
                    await execute_pipeline_run(db, pip)
                    ran += 1
                except Exception:
                    continue
            await db.commit()
        return ran

    def status(self) -> dict[str, Any]:
        jobs = []
        if self.started:
            for j in self.scheduler.get_jobs():
                jobs.append(
                    {
                        "id": j.id,
                        "next_run_time": j.next_run_time.isoformat() if j.next_run_time else None,
                    }
                )
        return {"running": self.started, "jobs": jobs, "stats": dict(self.stats)}


background_runner = BackgroundRunner()
