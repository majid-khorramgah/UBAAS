"""Image-plane point proposals. Bottom centre is not verified ground contact."""
from math import isfinite

def proposed_point(coords,mode):
    if not isinstance(coords,(list,tuple)) or len(coords)!=4 or any(type(v) not in (int,float) or not isfinite(v) for v in coords):
        raise ValueError("Bounding box coordinates required")
    x1,y1,x2,y2=coords
    if not 0<=x1<x2 or not 0<=y1<y2:raise ValueError("Invalid box")
    if mode=="centre":return ((x1+x2)/2,(y1+y2)/2)
    if mode=="bottom":return ((x1+x2)/2,y2)
    raise ValueError("Choose centre or bottom centre")
