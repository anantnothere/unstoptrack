"""Batch fraud analysis (schedule e.g. hourly via Render Cron Job).  python -m scripts.run_fraud_analysis"""
from app.db import SessionLocal
from app.services.fraud_analysis import run_analysis

if __name__ == "__main__":
    with SessionLocal() as db:
        print(run_analysis(db, days=30))
