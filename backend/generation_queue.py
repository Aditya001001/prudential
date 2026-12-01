"""In-process background queue for certificate generation.

No external services are required: jobs run on a dedicated background
thread inside the same process as the web app. A single worker thread
preserves the "one job at a time" semantics the queue-position/estimated-
wait logic in app_with_db.py already assumes.

Because the queue lives in memory, a job that was only "queued" or
"processing" when this process stops (app pool recycle, deploy, crash)
would otherwise be abandoned. `init_app` resumes any such rows at startup.
Since multiple app worker processes (e.g. gunicorn's --workers) each run
their own copy of this queue and could see the same leftover rows at the
same time, the actual claim of a job happens via an atomic conditional
UPDATE in app_with_db.process_generation_job, so only one of them ever
wins the race and runs it.
"""
import logging
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

logger = logging.getLogger(__name__)

_executor = None


def init_app(app):
    """Start the background worker thread and resume leftover jobs.

    Safe to call once per process at startup; a no-op if already called.
    """
    global _executor
    if _executor is not None:
        return
    _executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='generation-worker')
    _resume_pending_jobs(app)


def _resume_pending_jobs(app):
    try:
        from database import db, GenerationJob
        with app.app_context():
            pending = GenerationJob.query.filter(
                GenerationJob.status.in_(('queued', 'processing'))
            ).order_by(GenerationJob.created_at).all()
            pending_ids = [job.id for job in pending]
            # A job that was still "processing" when the previous process
            # stopped never finished; reset it so the atomic claim in
            # process_generation_job can pick it up as a fresh queued job.
            for job in pending:
                job.status = 'queued'
                job.started_at = None
            if pending:
                db.session.commit()
            db.session.remove()
    except Exception:
        # Most likely a fresh database whose tables do not exist yet; the
        # queue still works for new jobs, there is just nothing to resume.
        logger.exception('Unable to check for leftover generation jobs to resume')
        return
    if pending_ids:
        logger.warning('Resuming %d generation job(s) left over from a previous process start', len(pending_ids))
    for generation_id in pending_ids:
        _submit(generation_id)


def _submit(generation_id):
    def run():
        from generation_worker import run_generation_job
        try:
            run_generation_job(generation_id)
        except Exception:
            logger.exception('Unhandled error running generation job %s', generation_id)
    _executor.submit(run)


def enqueue_generation(app, generation_id):
    if _executor is None:
        raise RuntimeError('Generation queue has not been initialized; call generation_queue.init_app(app) at startup.')
    _submit(generation_id)
    return SimpleNamespace(id=f'thread-{generation_id}')
