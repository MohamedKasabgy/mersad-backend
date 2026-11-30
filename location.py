"""Quality selection of independent GPS sources, never coordinate averaging."""
from models import GPSReading

MAX_AGE_SECONDS=3
MAX_FUTURE_SECONDS=1
MAX_POSITION_ACCURACY_METERS=50
SOURCE_SWITCH_RATIO=0.70

def usable(reading, at):
    if reading is None or not reading.fix_ok or reading.latitude is None or reading.longitude is None:
        return False
    age=(at-reading.captured_at).total_seconds()
    return (-MAX_FUTURE_SECONDS<=age<=MAX_AGE_SECONDS
            and reading.horizontal_accuracy_m is not None
            and reading.horizontal_accuracy_m<=MAX_POSITION_ACCURACY_METERS)

def select_location(sample, previous_source=None):
    """Update derived flat fields; keep both original GPS records untouched."""
    external=sample.external_gps
    phone=sample.phone_gps
    # Older USB records remain compatible and retain explicit measurement time.
    if external is None and phone is None:
        external=GPSReading(captured_at=sample.position_captured_at or sample.captured_at,
            fix_ok=sample.fix_ok,latitude=sample.latitude,longitude=sample.longitude,
            horizontal_accuracy_m=sample.horizontal_accuracy_m,speed_mps=sample.speed_mps,
            speed_accuracy_mps=sample.speed_accuracy_mps)
        sample.external_gps=external
    candidates={name:reading for name,reading in [('external_gps',external),('phone_gps',phone)] if usable(reading,sample.captured_at)}
    selected=None
    if candidates:
        best=min(candidates,key=lambda name:candidates[name].horizontal_accuracy_m)
        if previous_source in candidates:
            current=candidates[previous_source]
            selected=best if candidates[best].horizontal_accuracy_m<current.horizontal_accuracy_m*SOURCE_SWITCH_RATIO else previous_source
        else:selected=best
    sample.position_source=selected
    sample.fix_ok=selected is not None
    if selected is None:
        sample.latitude=sample.longitude=sample.speed_mps=sample.horizontal_accuracy_m=sample.speed_accuracy_mps=None
        sample.position_captured_at=None
    else:
        reading=candidates[selected]
        sample.latitude=reading.latitude;sample.longitude=reading.longitude
        sample.horizontal_accuracy_m=reading.horizontal_accuracy_m
        sample.position_captured_at=reading.captured_at
        sample.speed_accuracy_mps=reading.speed_accuracy_mps
        # Keep uncertain speed out of event calculations and the selected display.
        sample.speed_mps=reading.speed_mps if reading.speed_accuracy_mps is None or reading.speed_accuracy_mps<=2 else None
    return sample
