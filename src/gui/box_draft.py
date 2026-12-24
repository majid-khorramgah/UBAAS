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
