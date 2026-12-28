"""Researcher-defined scalar fields (no automated inference)."""
import math,re
def validate_attributes(value):
    if not isinstance(value,dict) or len(value)>50:raise ValueError("Provide JSON object with up to 50 fields")
    out={}
    for k,v in value.items():
        if not isinstance(k,str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,49}",k):raise ValueError("Invalid field name")
        if type(v) not in (str,int,float,bool,type(None)):raise ValueError("Scalar values required")
        if isinstance(v,str) and (len(v)>2000 or "\x00" in v or any(0xD800<=ord(c)<=0xDFFF for c in v)):raise ValueError("Invalid text")
        if type(v) is float and not math.isfinite(v) or type(v) is int and abs(v)>2**53-1:raise ValueError("Invalid numeric value")
        out[k]=v
    return out


def patch_attributes(existing, changes, remove=()):
    """Explicit remove operation; null is a value, never an implicit deletion."""
    old=validate_attributes(existing)
    changes=validate_attributes(changes)
    if not isinstance(remove,(tuple,list)) or not all(isinstance(k,str) for k in remove) or len(set(remove))!=len(remove):
        raise ValueError("Invalid removal list")
    if set(remove)&set(changes):raise ValueError("Cannot set and remove the same field")
    # Validate removal names even when not present.
    validate_attributes(dict.fromkeys(remove))
    for k in remove:old.pop(k,None)
    old.update(changes)
    return validate_attributes(old)
