"""Generation task entry point, run on the in-process background queue's
worker thread. Imports the Flask app lazily so this module has no import-time
dependency on app_with_db (avoids circular imports)."""


def run_generation_job(generation_id):
    from app_with_db import app, process_generation_job
    with app.app_context():
        return process_generation_job(generation_id)
