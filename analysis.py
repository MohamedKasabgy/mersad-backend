"""Transparent prototype rules; thresholds require validation on real rides."""
import math
from datetime import timedelta

def distance_m(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371000 * 2 * math.asin(min(1, math.sqrt(h)))

def route_distance(point, route):
    if len(route) < 2:
        return None
    scale = math.cos(math.radians(point[0]))
    def xy(p):
        return ((p[1]-point[1])*111320*scale,(p[0]-point[0])*111320)
    best = float('inf')
    for a,b in zip(route,route[1:]):
        ax,ay=xy(a); bx,by=xy(b);dx=bx-ax;dy=by-ay
        t=max(0,min(1,-(ax*dx+ay*dy)/(dx*dx+dy*dy))) if dx*dx+dy*dy else 0
        best=min(best,math.hypot(ax+t*dx,ay+t*dy))
    return best

def classify(sample, previous, planned_route, speed_limit_kph=None):
    events=[]
    usable = sample.fix_ok and sample.horizontal_accuracy_m is not None and sample.horizontal_accuracy_m <= 25
    if usable and sample.speed_mps is not None:
        if previous and previous['fix_ok'] and previous['speed_mps'] is not None and previous['horizontal_accuracy_m'] is not None and previous['horizontal_accuracy_m']<=25 and previous.get('position_source')==sample.position_source and previous.get('boot_id')==sample.boot_id:
            from datetime import datetime
            dt=(sample.position_captured_at-datetime.fromisoformat(previous['position_captured_at'])).total_seconds() if sample.position_captured_at is not None and previous.get('position_captured_at') else 0
            if 0.5 <= dt <= 3:
                acceleration=(sample.speed_mps-previous['speed_mps'])/dt
                if abs(acceleration)>=3:
                    events.append(('Harsh Braking' if acceleration<0 else 'Sudden Acceleration',{'acceleration_mps2':round(acceleration,2),'source':sample.position_source,'threshold_mps2':3,'measurement_interval_s':dt}))
        if speed_limit_kph is not None and sample.speed_mps*3.6>speed_limit_kph+3:
            events.append(('Speeding',{'speed_kph':round(sample.speed_mps*3.6,1),'configured_limit_kph':speed_limit_kph,'tolerance_kph':3,'source':sample.position_source}))
    if usable and sample.latitude is not None and sample.longitude is not None:
        deviation=route_distance((sample.latitude,sample.longitude),planned_route)
        if deviation is not None and deviation>100:
            events.append(('Route Deviation',{'distance_from_route_m':round(deviation,1),'threshold_m':100}))
    # Raw acceleration includes gravity; 1 Hz snapshots cannot prove a sustained event.
    window=sample.motion_window
    if window is not None:
        age=(sample.device_ms-window.end_ms)&0xffffffff
        duration=(window.end_ms-window.start_ms)&0xffffffff
        if duration==1000 and age<=2500 and window.sample_count>=20 and window.peak_mps2>4 and window.over_threshold_ms>=200:
            events.append(('Potential Motion Event',{'motion_window':window.model_dump(),'threshold_mps2':4,'minimum_consecutive_duration_ms':200,'window_age_ms':age,'event_captured_at':(sample.captured_at-timedelta(milliseconds=age)).isoformat(),'minimum_sample_count':20,'calibrated_for_vehicle':False,'clock_uncertainty_ms':sample.clock_uncertainty_ms}))
    return events
