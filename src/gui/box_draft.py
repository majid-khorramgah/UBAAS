"""Frame-bound editable rectangle draft, validated in original image pixels."""
from dataclasses import dataclass
from math import isfinite

@dataclass(frozen=True)
class BoxDraft:
    context: object
    xyxy: tuple[float,float,float,float]

def normalized_box(a,b,width,height):
    x1,x2=sorted((float(a[0]),float(b[0])))
    y1,y2=sorted((float(a[1]),float(b[1])))
    if not all(map(isfinite,(x1,y1,x2,y2))):raise ValueError("Nonfinite box")
    x1,x2=max(0,x1),min(width,x2);y1,y2=max(0,y1),min(height,y2)
    if x2-x1<1 or y2-y1<1:raise ValueError("Empty or out-of-image box")
    return x1,y1,x2,y2


def box_edit_mode(coords, point, threshold):
    """Choose nearest corners/edges in source coordinates, then body/draw."""
    if coords is None:
        return "draw"
    x1,y1,x2,y2 = coords
    x,y = point
    if not (x1-threshold <= x <= x2+threshold and y1-threshold <= y <= y2+threshold):
        return "draw"
    h = min(("l","r"), key=lambda edge:abs(x-(x1 if edge=="l" else x2)))
    v = min(("t","b"), key=lambda edge:abs(y-(y1 if edge=="t" else y2)))
    # Cap hit tolerance to preserve a movable interior even on small boxes.
    near_x = abs(x-(x1 if h=="l" else x2)) <= min(threshold,(x2-x1)/3)
    near_y = abs(y-(y1 if v=="t" else y2)) <= min(threshold,(y2-y1)/3)
    if near_x and near_y:
        return v+h
    if near_x and y1<=y<=y2:
        return h
    if near_y and x1<=x<=x2:
        return v
    if x1<=x<=x2 and y1<=y<=y2:
        return "move"
    return "draw"


def edit_box(initial, mode, start, point, width, height):
    """Apply drag deltas without jumping to the cursor; clamp to source pixels."""
    if mode == "draw":
        return normalized_box(start,point,width,height)
    x1,y1,x2,y2=initial
    dx,dy=point[0]-start[0],point[1]-start[1]
    if not all(map(isfinite,(dx,dy))):
        raise ValueError("Nonfinite drag")
    if mode=="move":
        dx=max(-x1,min(width-x2,dx));dy=max(-y1,min(height-y2,dy))
        return x1+dx,y1+dy,x2+dx,y2+dy
    if mode not in {"t","b","l","r","tl","tr","bl","br"}:
        raise ValueError("Unknown box edit mode")
    if "l" in mode:x1=max(0,min(x2-1,x1+dx))
    if "r" in mode:x2=min(width,max(x1+1,x2+dx))
    if "t" in mode:y1=max(0,min(y2-1,y1+dy))
    if "b" in mode:y2=min(height,max(y1+1,y2+dy))
    return normalized_box((x1,y1),(x2,y2),width,height)
