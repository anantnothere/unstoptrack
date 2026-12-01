"""Train + register the advisory fraud model on synthetic data.  python -m scripts.train_model [n_clicks]"""
import json
import sys

from app.db import SessionLocal
from app.services.fraud_ml import train

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 100_000
    with SessionLocal() as db:
        m = train(db, n_clicks=n)
        print(m.version, json.dumps(m.metrics["xgb"]), "| validation:", m.validation_status)
