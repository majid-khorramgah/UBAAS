"""Bounded, descriptive image-coordinate histograms and headless research plots."""
from dataclasses import dataclass, asdict
from hashlib import sha256
from math import isfinite
from pathlib import Path
from io import BytesIO
from src.datasets.manifest import canonical, positive, digest
from src.analysis.behaviour_frequency import FrequencyReport
from src.analysis.temporal_distribution import TemporalReport

@dataclass(frozen=True, slots=True)
class SpatialPoint:
    track_id: int
    revision: int
    frame: int
    x: float
    y: float
    category_id: int | None = None
    definition_version: int | None = None

    def __post_init__(self):
        positive(self.track_id); positive(self.revision)
        if type(self.frame) is not int or self.frame < 0:
            raise ValueError('Invalid frame')
        for name in ('x', 'y'):
            v = getattr(self, name)
            if type(v) not in (int, float) or not isfinite(v) or v < 0:
                raise ValueError('Invalid coordinate')
            object.__setattr__(self, name, float(v) if v else 0.)
        if (self.category_id is None) != (self.definition_version is None):
            raise ValueError('Incomplete class reference')
        if self.category_id is not None:
            positive(self.category_id); positive(self.definition_version)

@dataclass(frozen=True, slots=True)
class HeatmapReport:
    project_id: int
    video_id: int
    video_sha256: str
    source_sha256: str
    width: int
    height: int
    columns: int
    rows: int
    category: tuple[int, int] | None
    counts: tuple[tuple[int, ...], ...]
    point_count: int
    unit: str = 'observed points per cell'
    coordinate_frame: str = 'image pixels (y down)'

    def to_json(self):
        return canonical({'schema_version': 1, **asdict(self)})

    @property
    def sha256(self):
        return sha256(self.to_json()).hexdigest()

    @property
    def eligible_for_training(self):
        return False


def build_heatmap(points, *, project_id, video_id, video_sha256, width, height,
                  columns=32, rows=18, category=None):
    """One video only; no interpolation, smoothing, or inferred occupancy."""
    for v in (project_id, video_id, width, height, columns, rows): positive(v)
    digest(video_sha256)
    if max(width, height)>100000 or columns>width or rows>height or rows*columns>100000:
        raise ValueError('Invalid grid')
    if type(points) is not tuple or len(points)>100000:
        raise ValueError('Expected bounded point tuple')
    if category is not None:
        if type(category) is not tuple or len(category)!=2: raise ValueError('Invalid category')
        for v in category: positive(v)
    seen=set(); revisions={}; geometry={}; counts=[[0]*columns for _ in range(rows)]; n=0
    for p in points:
        if not isinstance(p, SpatialPoint) or p.x>=width or p.y>=height:
            raise ValueError('Point outside image or invalid point')
        if revisions.setdefault(p.track_id,p.revision)!=p.revision:
            raise ValueError('Mixed track revisions')
        key=(p.track_id,p.frame)
        if geometry.setdefault(key,(p.x,p.y))!=(p.x,p.y):
            raise ValueError('Conflicting point geometry')
        label=(p.category_id,p.definition_version)
        full=(*key,*label)
        if full in seen: raise ValueError('Duplicate point label')
        seen.add(full)
    selected=set()
    for p in points:
        if category is not None and (p.category_id,p.definition_version)!=category: continue
        key=(p.track_id,p.frame)
        if key in selected: continue
        selected.add(key)
        counts[min(rows-1,int(p.y*rows/height))][min(columns-1,int(p.x*columns/width))]+=1
        n+=1
    ordered=sorted(points,key=lambda p:(p.track_id,p.frame,p.category_id or 0,p.definition_version or 0))
    source=sha256(canonical({'project_id':project_id,'video_id':video_id,'video_sha256':video_sha256,'points':[asdict(p) for p in ordered]})).hexdigest()
    return HeatmapReport(project_id,video_id,video_sha256,source,width,height,columns,rows,category,tuple(map(tuple,counts)),n)


def render_plot(report, *, metric=None, category=None, format='png', dpi=300):
    """Return image bytes; no pyplot state or GUI backend. No missing rates imputed."""
    if format not in ('png','svg') or type(dpi) is not int or not 72<=dpi<=600:
        raise ValueError('Invalid output settings')
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig=Figure(figsize=(8,5), layout='constrained'); FigureCanvasAgg(fig)
    ax=fig.add_subplot(111)
    if isinstance(report,HeatmapReport):
        if metric is not None or category is not None: raise ValueError('Filter at heatmap construction')
        im=ax.imshow(report.counts,extent=(0,report.width,report.height,0),origin='upper',interpolation='nearest',cmap='viridis',vmin=0,vmax=max(1,max(map(max,report.counts))))
        fig.colorbar(im,ax=ax,label=report.unit)
        ax.set(xlabel='Image x (px)',ylabel='Image y (px)',title='Observed spatial points')
    elif isinstance(report,FrequencyReport):
        if category is not None or metric not in ('frequency','total_duration'): raise ValueError('Invalid frequency metric')
        ax.bar([f'{c.category_id} v{c.definition_version}' for c in report.classes],[getattr(c,metric) for c in report.classes])
        ax.set(xlabel='Category ID / definition version',ylabel='Events' if metric=='frequency' else 'Summed event seconds',title='Behaviour statistics')
    elif isinstance(report,TemporalReport):
        if metric not in ('onsets','duration_seconds','onsets_per_hour') or type(category) is not tuple or len(category)!=2: raise ValueError('Invalid temporal selection')
        for v in category: positive(v)
        if not any((c.category_id,c.definition_version)==category for b in report.bins for c in b.classes): raise ValueError('Unknown category')
        for b in report.bins:
            c=next((c for c in b.classes if (c.category_id,c.definition_version)==category),None)
            value=getattr(c,metric) if c else None
            if value is not None and b.observation_seconds>0:
                ax.bar(b.start,value,width=b.end-b.start,align='edge',color='C0',edgecolor='white')
            else:
                ax.axvspan(b.start,b.end,color='0.8',alpha=.5)
        ax.set(xlim=(report.edges[0],report.edges[-1]),xlabel='Elapsed video time (s)',ylabel={'onsets':'Event onsets','duration_seconds':'Summed event seconds','onsets_per_hour':'Onsets / observation hour'}[metric],title=f'Temporal distribution: {category[0]} v{category[1]}')
    else: raise TypeError('Unsupported report')
    fig.text(.01,.005,f'Source SHA256: {report.sha256}',fontsize=6)
    buf=BytesIO(); fig.savefig(buf,format=format,dpi=dpi); fig.clear()
    return buf.getvalue()


def save_plot(report, path, *, metric=None, category=None, dpi=300):
    path=Path(path); format=path.suffix.lower().lstrip('.')
    payload=render_plot(report,metric=metric,category=category,format=format,dpi=dpi)
    with path.open('xb') as f: f.write(payload)
    return sha256(payload).hexdigest()
