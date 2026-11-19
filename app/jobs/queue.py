"""Small persistent in-process worker queue for local long-running operations."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import ProductionJob, utcnow


class JobQueue:
    def __init__(self, sessions: sessionmaker[Session], workers: int = 2):
        self.sessions = sessions
        self.executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="ebook-factory")
        self._events: dict[int, threading.Event] = {}
        self._lock = threading.Lock()

    def reconcile(self) -> None:
        with self.sessions() as session:
            for job in session.scalars(select(ProductionJob).where(
                ProductionJob.status.in_(["pending", "processing"])
            )):
                job.status = "failed"
                job.error_message = "Tarefa interrompida ao fechar o aplicativo; reenvie a operação para retomá-la."
                job.finished_at = utcnow()
            session.commit()

    def submit(self, kind: str, input_data: dict, operation: Callable) -> ProductionJob:
        with self.sessions() as session:
            job = ProductionJob(kind=kind, input_data=input_data, status="pending", progress=0)
            session.add(job)
            session.commit()
            session.refresh(job)
            job_id = job.id
        event = threading.Event()
        with self._lock:
            self._events[job_id] = event
        self.executor.submit(self._run, job_id, event, operation)
        with self.sessions() as session:
            return session.get(ProductionJob, job_id)

    def _run(self, job_id: int, cancel_event: threading.Event, operation: Callable) -> None:
        started = time.monotonic()
        with self.sessions() as session:
            job = session.get(ProductionJob, job_id)
            if job is None:
                return
            job.status = "processing"
            job.started_at = utcnow()
            session.commit()

        def update(progress: int, message: str) -> None:
            with self.sessions() as session:
                job = session.get(ProductionJob, job_id)
                if job and job.status == "processing":
                    job.progress = max(0, min(100, int(progress)))
                    job.message = message[:500]
                    session.commit()

        try:
            result = operation(update, cancel_event)
            if cancel_event.is_set():
                status, message = "cancelled", "Tarefa cancelada."
            else:
                status, message = "completed", str(result)[:1000]
            with self.sessions() as session:
                job = session.get(ProductionJob, job_id)
                if job:
                    job.status = status
                    job.progress = 100 if status == "completed" else job.progress
                    job.message = message
                    job.finished_at = utcnow()
                    job.duration_seconds = round(time.monotonic() - started, 3)
                    session.commit()
        except InterruptedError as exc:
            self._finish(job_id, "cancelled", str(exc), started)
        except Exception as exc:
            self._finish(job_id, "failed", f"{type(exc).__name__}: {exc}"[:1000], started)
        finally:
            with self._lock:
                self._events.pop(job_id, None)

    def _finish(self, job_id: int, status: str, error: str, started: float) -> None:
        with self.sessions() as session:
            job = session.get(ProductionJob, job_id)
            if job:
                job.status = status
                job.error_message = error
                job.message = error
                job.finished_at = datetime.now(timezone.utc)
                job.duration_seconds = round(time.monotonic() - started, 3)
                session.commit()

    def cancel(self, job_id: int) -> bool:
        with self._lock:
            event = self._events.get(job_id)
        if event is None:
            return False
        event.set()
        return True

    def shutdown(self) -> None:
        self.executor.shutdown(wait=False, cancel_futures=True)
