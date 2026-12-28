"""Explicit recovery target validation."""
from dataclasses import dataclass
DOMAINS=("box","state","assignment","lifecycle","topology","trajectory","behaviour")
def _id(x):return type(x) is int and x>0
@dataclass(frozen=True)
class RecoveryCommand:
    domain:str
    operation:str
    entity_id:int
    revision:int|None
    track_id:int|None=None
    track_revision:int|None=None
    target_revision:int|None=None
    topology_revisions:tuple=()
    def __post_init__(self):
        if self.domain not in DOMAINS or self.operation not in ("undo","redo","restore") or not _id(self.entity_id):raise ValueError("Invalid recovery target")
        if self.domain=="topology":
            if self.operation=="restore" or self.revision is not None or any(x is not None for x in (self.track_id,self.track_revision,self.target_revision)):raise ValueError("Topology requires participant revisions")
            if not self.topology_revisions or len({i for i,_ in self.topology_revisions})!=len(self.topology_revisions) or any(not _id(i) or not _id(r) for i,r in self.topology_revisions):raise ValueError("Invalid topology revisions")
            return
        if self.topology_revisions or not _id(self.revision):raise ValueError("Expected revision required")
        if self.domain=="behaviour":
            if self.track_id is not None or self.track_revision is not None:raise ValueError("Event-local revision")
        elif not _id(self.track_id) or self.domain!="box" and self.entity_id!=self.track_id:raise ValueError("Track required")
        if self.domain=="trajectory":
            if not _id(self.track_revision):raise ValueError("Track revision required")
        elif self.track_revision is not None:raise ValueError("Unexpected revision")
        if self.operation=="restore":
            if self.domain not in ("trajectory","behaviour") or not _id(self.target_revision) or self.target_revision>=self.revision:raise ValueError("Earlier revision required")
        elif self.target_revision is not None:raise ValueError("Unexpected target")
def validate_batch(commands):
    commands=tuple(commands)
    if not commands or len(commands)>50 or not all(isinstance(c,RecoveryCommand) for c in commands):raise ValueError("Select 1–50 commands")
    if len({(c.domain,c.entity_id) for c in commands})!=len(commands):raise ValueError("Duplicate target")
    return commands
