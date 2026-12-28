"""Validation for optional definition metadata and event-kind constraints."""
import re
from math import isfinite

def validate_kind(kind,start,end):
    if kind not in ("any","point","state"):raise ValueError("Invalid permitted event kind")
    if kind=="point" and start!=end:raise ValueError("This definition requires a Point Event")
    if kind=="state" and start>=end:raise ValueError("This definition requires a positive-duration State Event")

def _finite_number(value):
    if type(value) not in (int,float):return False
    try:return isfinite(value)
    except OverflowError:return False

def normalize_fields(fields):
    if not isinstance(fields,dict) or len(fields)>50:raise ValueError("Custom field declarations must be an object with at most 50 fields")
    out={}
    for name,value in fields.items():
        if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,49}",name):
            raise ValueError("Invalid custom field name")
        if not isinstance(value,dict) or set(value)!={"type","value"}:raise ValueError("Custom definition fields need type and value")
        kind,v=value["type"],value["value"]
        valid=(kind=="text" and isinstance(v,str) and len(v)<=5000 or
               kind=="number" and _finite_number(v) or
               kind=="integer" and type(v) is int or
               kind=="boolean" and type(v) is bool)
        if not valid:raise ValueError(f"{name}: incorrect typed value")
        out[name]={"type":kind,"value":v}
    return out

def normalize_shortcuts(primary,aliases):
    if not isinstance(aliases,(tuple,list)) or len(aliases)>3:raise ValueError("At most three alternate behaviour shortcuts")
    result=[]
    for key in aliases:
        if not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9]",key):raise ValueError("Behaviour shortcuts are one ASCII letter/digit")
        key=key.upper()
        if key==primary or key in result:raise ValueError("Duplicate behaviour shortcut")
        result.append(key)
    return result

def validate_hierarchy(parents):
    """Parent references by immutable project-local behaviour code."""
    for child,parent in parents.items():
        seen={child}
        while parent is not None:
            if parent not in parents:raise ValueError(f"{child}: unknown parent {parent}")
            if parent in seen:raise ValueError(f"{child}: behaviour hierarchy cycle")
            seen.add(parent)
            if len(seen)>64:raise ValueError("Behaviour hierarchy exceeds 64 levels")
            parent=parents[parent]

def ordered_definitions(items,existing):
    """Deterministic parent-before-child ordering; reject missing or cyclic parents."""
    by_code={x.code:x for x in items}
    parents={**existing,**{x.code:x.parent_code for x in items}}
    validate_hierarchy(parents)
    result=[];done=set()
    def visit(code):
        if code in done:return
        p=by_code[code].parent_code
        if p in by_code:visit(p)
        done.add(code);result.append(by_code[code])
    for code in by_code:visit(code)
    return result
