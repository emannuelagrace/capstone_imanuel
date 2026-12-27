"""Pekerjaan latar belakang Celery. Tidak ada crawler dan tidak ada keputusan otomatis: hanya penyampaian event, pengingat,
eskalasi, pemeriksaan URL terkurasi mingguan, dan (bila diaktifkan) asisten AI yang menyusun draf."""
import logging

from celery import Celery
from celery.schedules import crontab

from app.platform.events import process_outbox
from app.shared.config import settings
from app.shared.database import SessionLocal

logger = logging.getLogger("rcip.worker")
celery_app = Celery("rcip_tasks", broker=settings.REDIS_URL, backend=settings.REDIS_URL)
celery_app.conf.timezone = "Asia/Jakarta"
celery_app.conf.beat_schedule = {
    "outbox-every-10s": {"task": "app.worker.publish_outbox_events", "schedule": 10.0},
    # FR-RKM-010: cek dokumen NOT_YET_IN_FORCE yang tanggal berlakunya sudah tiba, setiap jam
    "activate-due-documents-hourly": {"task": "app.worker.activate_due_documents", "schedule": 3600.0},
    # tenggat kewajiban, bukti kedaluwarsa, eskalasi keterlambatan, konfirmasi pemilik, temuan kesenjangan
    "compliance-daily": {"task": "app.worker.run_compliance_daily", "schedule": crontab(hour=1, minute=10)},
    # Q-04: satu pekerjaan mingguan atas ≤ 15 URL yang sudah disetujui Manajer
    "curated-urls-weekly": {"task": "app.worker.check_curated_urls", "schedule": crontab(hour=2, minute=20, day_of_week=0)},
}
if settings.AGENT_ENABLED:
    celery_app.conf.beat_schedule["ai-drafts-daily"] = {"task": "app.worker.run_agent_pipeline", "schedule": crontab(hour=3, minute=15)}


def _with_session(fn):
    with SessionLocal() as db:
        out = fn(db)
        db.commit()
        return out


@celery_app.task
def publish_outbox_events() -> int:
    return _with_session(process_outbox)


@celery_app.task
def activate_due_documents() -> int:
    from app.corpus.services import activate_due_documents as run
    return _with_session(lambda db: len(run(db)))


@celery_app.task
def run_compliance_daily() -> dict:
    from app.compliance.scheduled import run_daily
    return _with_session(run_daily)


@celery_app.task
def check_curated_urls() -> int:
    from app.corpus.fetcher import check_curated
    return _with_session(lambda db: len(check_curated(db)))


@celery_app.task
def run_agent_pipeline() -> dict:
    if not settings.AGENT_ENABLED:
        return {"skipped": "AGENT_ENABLED=false"}
    from app.agent.pipeline import execute_run, start_run
    with SessionLocal() as db:
        rid = start_run(db, "SCHEDULED")
    return execute_run(rid)
