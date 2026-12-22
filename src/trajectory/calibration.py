"""Planar, fixed-camera image-to-local-metre calibration with independent checks."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from math import hypot, isfinite
from numbers import Real

import numpy as np

from src.trajectory.models import _integer, _number


class OutsideCalibration(ValueError):
    """Point is outside the supported image region."""


def _real(value, name):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite real number.")
    try:
        v = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} outside numeric range.") from exc
    if not isfinite(v) or abs(v) > 1e12:
        raise ValueError(f"{name} outside supported numeric range.")
    return v


def _label(value, name):
    if not isinstance(value, str) or not value.strip() or len(value) > 500 or "\x00" in value or any(
            0xD800 <= ord(c) <= 0xDFFF for c in value):
        raise ValueError(f"Invalid {name}.")
    return value.strip()


@dataclass(frozen=True)
class CalibrationLandmark:
    pixel_x: float
    pixel_y: float
    ground_x_m: float
    ground_y_m: float

    def __post_init__(self):
        for field in ("pixel_x", "pixel_y", "ground_x_m", "ground_y_m"):
            object.__setattr__(self, field, _real(getattr(self, field), field))
        if min(self.pixel_x, self.pixel_y) < 0:
            raise ValueError("Negative image coordinate.")


@dataclass(frozen=True)
class CalibrationSpec:
    project_id: int
    video_id: int
    width: int
    height: int
    first_frame: int
    last_frame: int
    controls: tuple[CalibrationLandmark, ...]
    checks: tuple[CalibrationLandmark, ...]
    max_error_m: float
    coordinate_frame: str
    reviewer_id: str
    reason: str
    fixed_camera_planar_confirmed: bool

    def __post_init__(self):
        for f in ("project_id","video_id","width","height"):
            _integer(getattr(self,f),f,1)
        _integer(self.first_frame,"first_frame")
        _integer(self.last_frame,"last_frame",self.first_frame)
        if self.fixed_camera_planar_confirmed is not True:
            raise ValueError("Explicit fixed-camera planar-scene confirmation required.")
        for f in ("coordinate_frame","reviewer_id","reason"):
            object.__setattr__(self,f,_label(getattr(self,f),f))
        object.__setattr__(self,"max_error_m",_number(self.max_error_m,"max_error_m"))
        if not 0 < self.max_error_m <= 1e12:
            raise ValueError("Positive finite acceptance limit required.")
        for name, minimum in (("controls",4),("checks",3)):
            seq = getattr(self,name)
            if not isinstance(seq,(tuple,list)) or not minimum <= len(seq) <= 64 or not all(
                    isinstance(p,CalibrationLandmark) for p in seq):
                raise ValueError(f"{name} requires {minimum}–64 landmarks.")
            object.__setattr__(self,name,tuple(seq))
        pts = self.controls + self.checks
        if any(p.pixel_x > self.width or p.pixel_y > self.height for p in pts):
            raise ValueError("Landmark lies outside original image.")
        for keys in (("pixel_x","pixel_y"),("ground_x_m","ground_y_m")):
            if len({tuple(getattr(p,k) for k in keys) for p in pts}) != len(pts):
                raise ValueError("Landmarks must be distinct, including independent checks.")

    @property
    def fingerprint(self):
        payload=json.dumps({"schema":"ubaas-ground-plane-v1",**asdict(self)},sort_keys=True,
                           separators=(",",":"),ensure_ascii=True,allow_nan=False)
        return sha256(payload.encode()).hexdigest()


def _cross(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def _hull(points):
    pts=sorted(set(points))
    def half(seq):
        out=[]
        for p in seq:
            while len(out)>1 and _cross(out[-2],out[-1],p)<=0:
                out.pop()
            out.append(p)
        return out
    hull=tuple(half(pts)[:-1]+half(reversed(pts))[:-1])
    if len(hull)<3:
        raise ValueError("Collinear calibration landmarks.")
    return hull


def _inside(hull,p):
    return all(_cross(a,b,p)>=-1e-10*max(1.,hypot(b[0]-a[0],b[1]-a[1]))
               for a,b in zip(hull,hull[1:]+hull[:1]))


def _normalized(points):
    p=np.asarray(points,dtype=np.float64)
    centre=p.mean(axis=0)
    mean_distance=np.linalg.norm(p-centre,axis=1).mean()
    if mean_distance<=0 or not np.isfinite(mean_distance):
        raise ValueError("Degenerate calibration coordinates.")
    scale=np.sqrt(2)/mean_distance
    t=np.array([[scale,0,-scale*centre[0]],[0,scale,-scale*centre[1]],[0,0,1.]])
    return (p-centre)*scale,t


def _project(matrix,x,y):
    h=np.asarray(matrix,dtype=np.float64)
    v=np.array([x,y,1.])
    q=h@v
    denom_scale=np.linalg.norm(h[2])*np.linalg.norm(v)
    if not np.all(np.isfinite(q)) or abs(q[2]) <= 1e-12*denom_scale:
        raise ValueError("Projection is too close to the projective horizon.")
    result=tuple(float(i) for i in q[:2]/q[2])
    if not all(isfinite(i) and abs(i)<=1e12 for i in result):
        raise ValueError("Projection outside numeric range.")
    return result


@dataclass(frozen=True)
class FittedCalibration:
    spec: CalibrationSpec
    matrix: tuple[tuple[float,...],...]
    image_hull: tuple[tuple[float,float],...]
    control_errors_m: tuple[float,...]
    check_errors_m: tuple[float,...]

    @property
    def check_rmse_m(self):
        return float(np.sqrt(np.mean(np.square(self.check_errors_m))))

    def project(self,x,y):
        x,y=_real(x,"x"),_real(y,"y")
        if not _inside(self.image_hull,(x,y)):
            raise OutsideCalibration("Outside calibrated control hull.")
        return _project(self.matrix,x,y)


def fit_calibration(spec: CalibrationSpec) -> FittedCalibration:
    """Normalized DLT fit; checks never enter fit. Reject unstable or failed calibrations."""
    if not isinstance(spec,CalibrationSpec):
        raise TypeError("Expected CalibrationSpec.")
    image=tuple((p.pixel_x,p.pixel_y) for p in spec.controls)
    ground=tuple((p.ground_x_m,p.ground_y_m) for p in spec.controls)
    hull=_hull(image)
    _hull(ground)
    check_image=tuple((p.pixel_x,p.pixel_y) for p in spec.checks)
    _hull(check_image)
    _hull(tuple((p.ground_x_m,p.ground_y_m) for p in spec.checks))
    if not all(_inside(hull,p) for p in check_image):
        raise ValueError("Independent checks must lie inside control hull.")
    try:
        a,ta=_normalized(image); b,tb=_normalized(ground)
        rows=[]
        for (x,y),(u,v) in zip(a,b):
            rows.extend([[-x,-y,-1,0,0,0,u*x,u*y,u],
                         [0,0,0,-x,-y,-1,v*x,v*y,v]])
        _,s,vt=np.linalg.svd(np.asarray(rows),full_matrices=True)
        if s[7] <= s[0]*1e-10 or (len(s)==9 and s[8]>=s[7]*.5):
            raise ValueError("Ill-conditioned or ambiguous calibration fit.")
        hn=vt[-1].reshape(3,3)
        singular=np.linalg.svd(hn,compute_uv=False)
        if singular[-1]<=singular[0]*1e-10:
            raise ValueError("Singular homography.")
        h=np.linalg.inv(tb)@hn@ta
        h=h/np.linalg.norm(h)
        if not np.all(np.isfinite(h)):
            raise ValueError("Nonfinite homography.")
        # Denominator is affine in the image; a sign change at hull vertices
        # means the projective horizon crosses the calibrated region.
        denominators=[float(h[2]@np.array([x,y,1.])) for x,y in hull]
        if min(denominators)<=0<=max(denominators):
            raise ValueError("Projective horizon intersects calibration hull.")
        matrix=tuple(tuple(float(i) for i in row) for row in h)
        def errors(points):
            return tuple(hypot(u-p.ground_x_m,v-p.ground_y_m)
                         for p in points for u,v in [_project(matrix,p.pixel_x,p.pixel_y)])
        control,check=errors(spec.controls),errors(spec.checks)
        if max(control+check)>spec.max_error_m:
            raise ValueError("Calibration exceeds declared landmark error tolerance.")
        return FittedCalibration(spec,matrix,hull,control,check)
    except np.linalg.LinAlgError as exc:
        raise ValueError("Calibration linear algebra failed.") from exc


def calibration_from_dict(payload):
    """Load exact versioned schema; recompute fit rather than trusting a supplied matrix."""
    if not isinstance(payload,dict) or payload.get("schema")!="ubaas-ground-plane-v1":
        raise ValueError("Unsupported calibration schema.")
    values={k:v for k,v in payload.items() if k!="schema"}
    if set(values)!=set(CalibrationSpec.__dataclass_fields__):
        raise ValueError("Invalid calibration fields.")
    for name in ("controls","checks"):
        if not isinstance(values[name],list):
            raise ValueError("Expected landmark list.")
        try:
            values[name]=tuple(CalibrationLandmark(**p) for p in values[name])
        except TypeError as exc:
            raise ValueError("Malformed landmark.") from exc
    return CalibrationSpec(**values)
