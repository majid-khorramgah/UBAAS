"""Presentation-only time precision; never quantizes stored research timestamps."""
from math import isfinite

def format_time(seconds,precision=3,*,clock=False):
    if type(precision) is not int or not 0<=precision<=6 or type(seconds) not in (int,float) or not isfinite(seconds) or seconds<0:
        raise ValueError("Invalid display time or precision")
    if not clock:return f"{seconds:.{precision}f} s"
    scale=10**precision
    ticks=round(seconds*scale)
    hours,ticks=divmod(ticks,3600*scale);minutes,ticks=divmod(ticks,60*scale);secs,fraction=divmod(ticks,scale)
    return f"{hours:02}:{minutes:02}:{secs:02}"+(f".{fraction:0{precision}d}" if precision else "")


def frame_time(frame,fps,frame_count):
    """Exact nominal-frame timestamp; no rounding stored timestamps."""
    if type(frame) is not int or type(frame_count) is not int or not 0<=frame<frame_count:
        raise ValueError("Frame outside decoded video")
    if type(fps) not in (int,float) or not isfinite(fps) or fps<=0:raise ValueError("Invalid FPS")
    return frame/fps


def nearest_observed_frame(frame,ranges):
    """Nearest confirmed frame within compact inclusive ranges, ties earlier."""
    if type(frame) is not int or frame<0:raise ValueError("Invalid frame")
    candidates=[]
    for a,b in ranges:
        if type(a) is not int or type(b) is not int or not 0<=a<=b:raise ValueError("Invalid coverage range")
        candidates.append(max(a,min(b,frame)))
    if not candidates:raise ValueError("No observed frames")
    return min(candidates,key=lambda x:(abs(x-frame),x))
