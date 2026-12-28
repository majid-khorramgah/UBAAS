"""Pure definition catalogue filtering, shared by browse and selected export."""
SORT_FIELDS=("code","name","dimension","exclusive_group","parent_code","event_kind","shortcut","is_active")
def browse_definitions(specs, *, query="", active=None, dimension=None, event_kind=None, sort="code", descending=False):
    if sort not in SORT_FIELDS or active not in (None,True,False) or event_kind not in (None,"any","state","point"):
        raise ValueError("Invalid catalogue filter")
    needle=query.strip().casefold()
    rows=[]
    for spec in specs:
        if active is not None and spec.is_active != active:continue
        if dimension is not None and spec.dimension != dimension:continue
        if event_kind is not None and spec.event_kind != event_kind:continue
        fields=(spec.code,spec.name,spec.definition,spec.dimension,spec.exclusive_group,spec.parent_code,spec.event_kind,
                spec.shortcut,*spec.alternate_shortcuts,"active" if spec.is_active else "archived")
        if needle and not any(needle in str(x or "").casefold() for x in fields):continue
        rows.append(spec)
    return tuple(sorted(rows,key=lambda s:(str(getattr(s,sort) if getattr(s,sort) is not None else "").casefold(),s.code),reverse=descending))
