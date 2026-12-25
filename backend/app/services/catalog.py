from app.schemas.models import Sport

_NAMES = ["Cricket", "Badminton", "Basketball", "Tennis", "Fitness and strength", "Yoga"]


def list_sports() -> list[Sport]:
    return [Sport(slug=n.split()[0].lower(), name=n, analysis_available=n.startswith("Fitness")) for n in _NAMES]
