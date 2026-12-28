"""Validated appearance-only settings."""
import re
FLAGS=("boxes","ids","paths","behaviours","points","lines","arrows","selected_only","endpoints")
BOUNDS={"opacity":(10,100),"font":(6,72),"first":(0,2000000000),"last":(0,2000000000),"thickness":(1,12),"point_size":(1,20)}
def validate_overlay(data):
    if not isinstance(data,dict) or set(data)!=set(FLAGS)|set(BOUNDS)|{"range","point_color"}:raise ValueError("Invalid overlay keys")
    if any(type(data[k]) is not bool for k in FLAGS):raise ValueError("Invalid visibility")
    if any(type(data[k]) is not int or not a<=data[k]<=b for k,(a,b) in BOUNDS.items()):raise ValueError("Invalid value")
    if type(data["range"]) is not int or data["range"] not in (100,-1,0,-2):raise ValueError("Invalid path range")
    if data["point_color"] is not None and (not isinstance(data["point_color"],str) or not re.fullmatch(r"#[0-9a-fA-F]{6}",data["point_color"])):raise ValueError("Invalid point colour")
    return dict(data)
