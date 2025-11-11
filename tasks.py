from yourapp import db
from yourapp.models import TimeCapsule
from datetime import datetime

def unlock_time_capsules():
    now = datetime.utcnow()
    capsules = TimeCapsule.query.filter_by(is_unlocked=False).filter(TimeCapsule.unlock_date <= now).all()
    for capsule in capsules:
        capsule.is_unlocked = True
    if capsules:
        db.session.commit()
