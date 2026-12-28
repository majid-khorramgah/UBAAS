"""Pure quality catalogue filters; counts derive from the complete scoped report."""
import csv

def filter_findings(findings, *, severity=None,domain=None,query=""):
    needle=query.strip().casefold()
    return tuple(f for f in findings if (severity is None or f[0]==severity) and
                 (domain is None or f[1]==domain) and
                 (not needle or any(needle in str(v).casefold() for v in f)))

def export_findings(path, findings):
    def safe(v):
        # Never interpret research text beginning with a spreadsheet formula.
        value=str(v)
        return "'"+value if value.lstrip().startswith(("=","+","-","@","\t","\r")) else value
    with open(path,"w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.writer(stream);writer.writerow(("severity","domain","entity_id","finding"))
        writer.writerows(tuple(safe(v) for v in f) for f in findings)

def adjacent_review_id(ordered_ids, current, direction):
    """No implicit wrap or skip: an empty selection can start at either endpoint."""
    if direction not in (-1,1):raise ValueError("Invalid direction")
    ids=tuple(ordered_ids)
    if not ids:return None
    if current not in ids:return ids[0] if direction==1 else ids[-1]
    index=ids.index(current)+direction
    return ids[index] if 0<=index<len(ids) else None
