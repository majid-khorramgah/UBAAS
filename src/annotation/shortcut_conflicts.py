"""Prefix conflicts for normalized key sequences (independent of Qt)."""

def conflicts(a,b):
    if not a or not b:
        raise ValueError("Empty keyboard binding")
    n=min(len(a),len(b))
    return tuple(a[:n])==tuple(b[:n])


def check_bindings(bindings):
    """Raise for identical sequences or sequences which mask each other."""
    seen=[]
    for owner,sequence in bindings:
        for prior,other in seen:
            if conflicts(sequence,other):
                raise ValueError(f"Shortcut conflict: {prior} / {owner} (identical or prefix)")
        seen.append((owner,sequence))
