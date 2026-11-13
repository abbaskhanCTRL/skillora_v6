"""
Synthetic Outcomes Simulation Script
Populates the outcomes table with flagged synthetic career outcomes
(applied, interviewed, offered, hired, rejected) for testing admin analytics.
Seeds: 42
Flags: is_synthetic = True, consent_research = True
"""
import sys
import random
import uuid
import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

RANDOM_SEED = 42
random.seed(RANDOM_SEED)

STATUSES = ["applied", "interviewed", "offered", "hired", "rejected", "no_response"]

def generate_synthetic_outcomes(count=150):
    outcomes = []
    base_date = datetime.date(2026, 1, 15)
    
    for i in range(count):
        oid = str(uuid.uuid4())
        user_id = str(uuid.uuid4())
        status = random.choices(STATUSES, weights=[0.25, 0.25, 0.15, 0.15, 0.15, 0.05])[0]
        readiness = round(random.gauss(68.0, 14.0), 2)
        readiness = max(20.0, min(99.0, readiness))
        
        # Correlate hired/offered with higher readiness
        if status in ["hired", "offered"]:
            readiness = max(65.0, readiness)
            
        app_date = base_date + datetime.timedelta(days=random.randint(0, 200))
        
        outcomes.append({
            "id": oid,
            "user_id": user_id,
            "target_role": "Software Engineer",
            "company": f"TechCorp {random.randint(1, 20)}",
            "application_date": app_date.isoformat(),
            "status": status,
            "predicted_readiness_at_time": readiness,
            "consent_research": True,
            "is_synthetic": True,
            "comment": "Synthetic simulation test outcome for admin analytics validation"
        })
        
    print(f"[Simulate Outcomes] Generated {len(outcomes)} synthetic outcomes with seed {RANDOM_SEED}.")
    print(f"                    Distribution: Hired={sum(1 for o in outcomes if o['status']=='hired')}, "
          f"Offered={sum(1 for o in outcomes if o['status']=='offered')}, "
          f"Rejected={sum(1 for o in outcomes if o['status']=='rejected')}")
    return outcomes

if __name__ == "__main__":
    generate_synthetic_outcomes()

