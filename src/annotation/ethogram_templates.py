"""Immutable, versioned, definition-only template envelopes and import planning."""
from dataclasses import asdict,replace
from hashlib import sha256
import json
import re
from .ethogram import EthogramDefinition
from .ethogram_extensions import ordered_definitions

SCHEMA="ubaas-ethogram-template-v1"

def _digest(obj):
    return sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf-8")).hexdigest()

def validate_catalogue(specs):
    specs=tuple(specs)
    if len({s.code for s in specs})!=len(specs):raise ValueError("Duplicate definition code")
    ordered_definitions(specs,{})
    keys={}
    for spec in specs:
        if not spec.is_active:continue
        for key in (spec.shortcut,*spec.alternate_shortcuts):
            if not key:continue
            if key in keys:raise ValueError(f"{key}: shortcut conflict ({keys[key]}, {spec.code})")
            keys[key]=spec.code
    return specs

def make_template(name,version,specs,*,previous_sha256=None):
    if not isinstance(name,str) or not name.strip() or len(name)>150:raise ValueError("Template name required (max 150 characters)")
    if type(version) is not int or version<1:raise ValueError("Positive integer template version required")
    if version==1 and previous_sha256 is not None or version>1 and (
        not isinstance(previous_sha256,str) or not re.fullmatch(r"[a-f0-9]{64}",previous_sha256)):
        raise ValueError("Later template versions require the previous template SHA-256")
    rows=validate_catalogue(specs)
    body={"schema":SCHEMA,"name":name.strip(),"version":version,"previous_sha256":previous_sha256,
          "definitions":[asdict(x) for x in sorted(rows,key=lambda x:x.code)]}
    return {**body,"sha256":_digest(body)}

def verify_template(obj):
    if not isinstance(obj,dict) or set(obj)!={"schema","name","version","previous_sha256","definitions","sha256"} or obj["schema"]!=SCHEMA:
        raise ValueError("Invalid template envelope")
    rows=obj["definitions"]
    if not isinstance(rows,list) or len(rows)>20000:raise ValueError("Invalid template definitions")
    try:
        if _digest({k:v for k,v in obj.items() if k!="sha256"})!=obj["sha256"]:raise ValueError("Template checksum mismatch")
        specs=tuple(EthogramDefinition(**x) for x in rows)
    except TypeError as exc:raise ValueError("Invalid template definition") from exc
    if make_template(obj["name"],obj["version"],specs,previous_sha256=obj["previous_sha256"])!=obj:
        raise ValueError("Noncanonical template")
    return specs

def preview_import(current,selected,policy):
    """Validate final hierarchy, immutable operational profiles and keys.
    Reject key/dependency moves requiring temporary invalid catalogue state.
    """
    if policy not in ("skip","update","reject"):raise ValueError("Unknown import policy")
    current=tuple(current);selected=tuple(selected)
    before={x.code:x for x in current}
    if len({x.code for x in selected})!=len(selected):raise ValueError("Duplicate selected code")
    pending=[]
    for spec in selected:
        old=before.get(spec.code)
        if old is not None:
            if policy=="reject":raise ValueError(f"{spec.code}: already exists")
            if policy=="skip":continue
            if old.operational_profile is not None and old.operational_profile!=spec.operational_profile:raise ValueError(f"{spec.code}: immutable operational profile")
        pending.append(spec)
    final=before|{s.code:s for s in pending}
    validate_catalogue(final.values())
    ordered=ordered_definitions(pending,{s.code:s.parent_code for s in current})
    # Match the actual sequential service writes. No hidden temporary revisions.
    work=dict(before)
    def keys(spec):
        return {k for k in (spec.shortcut,*spec.alternate_shortcuts) if k} if spec.is_active else set()
    owners={}
    for current_spec in current:
        for key in keys(current_spec):owners[key]=current_spec.code
    for spec in ordered:
        old=work.get(spec.code)
        if old is not None:
            for key in keys(old):
                if owners.get(key)==old.code:owners.pop(key)
        for key in keys(spec):
            if key in owners:raise ValueError(f"{spec.code}: staged key {key} conflicts with {owners[key]}; release old key separately")
            owners[key]=spec.code
        work[spec.code]=spec
        seen={spec.code};parent=spec.parent_code
        while parent is not None:
            if parent not in work or parent in seen or len(seen)>=64:
                raise ValueError(f"{spec.code}: staged hierarchy conflict; resolve old parent separately")
            seen.add(parent);parent=work[parent].parent_code
    return tuple(ordered),len(selected)-len(pending)

def bulk_patch(specs,changes):
    """Apply only explicitly checked metadata fields; preserve code and keys."""
    if not isinstance(changes,dict) or not changes or set(changes)-{"color","dimension","exclusive_group","event_kind","is_active"}:
        raise ValueError("Choose supported bulk metadata")
    return tuple(replace(x,**changes) for x in specs)
