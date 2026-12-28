"""Convert reviewer-selected gap units to CFR frame limit."""
from math import floor,isfinite
def max_gap_frames(unit,frames,seconds,fps,unlimited=False):
    if type(unlimited) is not bool:raise ValueError("Invalid flag")
    if unlimited:return None
    if unit=="frames":
        if type(frames) is not int or not 1<=frames<=1_000_000_000:raise ValueError("Invalid gap")
        return frames
    if unit!="seconds" or any(type(x) not in (int,float) or not isfinite(x) or x<=0 for x in (seconds,fps)):
        raise ValueError("Invalid seconds or fps")
    value=floor(seconds*fps+1e-9)
    if not 1<=value<=1_000_000_000:raise ValueError("Gap out of range")
    return value
