"""Presentation-only timeline preferences; never change research data."""
from dataclasses import dataclass
import json

@dataclass(frozen=True)
class LanePreference:
    key:str
    hidden:bool=False
    locked:bool=False
    collapsed:bool=False
    def __post_init__(self):
        if not isinstance(self.key,str) or not self.key or len(self.key)>1000:raise ValueError("Invalid lane key")
        if any(type(x) is not bool for x in (self.hidden,self.locked,self.collapsed)):raise ValueError("Invalid flags")

def lane_key(mode,identity,code=None,kind=None):
    return json.dumps([mode,identity,code,getattr(kind,"value",kind)],ensure_ascii=False,separators=(",",":"))

def decode_preferences(data):
    if not isinstance(data,list) or len(data)>10000:raise ValueError("Invalid layout")
    try:out=tuple(LanePreference(**x) for x in data)
    except TypeError as exc:raise ValueError("Invalid preference") from exc
    if len({x.key for x in out})!=len(out):raise ValueError("Duplicate lane")
    return out

def presentation_groups(rows,key_for,prefs):
    groups={}
    for row in rows:groups.setdefault(key_for(row),[]).append(row)
    index={p.key:p for p in prefs}
    keys=[p.key for p in prefs if p.key in groups]+[k for k in groups if k not in index]
    return tuple((k,tuple(groups[k]),index.get(k,LanePreference(k))) for k in keys if not index.get(k,LanePreference(k)).hidden)
