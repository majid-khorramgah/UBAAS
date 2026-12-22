"""Numerical calibration and independent validation, without database access."""
from dataclasses import asdict,replace
import json
import pytest
import numpy as np
from src.trajectory.calibration import (
    CalibrationLandmark as L, CalibrationSpec, fit_calibration, calibration_from_dict, OutsideCalibration,
)


def specification(**kw):
    controls=tuple(L(x,y,x/10,-y/10) for x,y in ((0,0),(300,0),(300,200),(0,200)))
    checks=tuple(L(x,y,x/10,-y/10) for x,y in ((30,30),(250,45),(150,150)))
    return CalibrationSpec(**(dict(project_id=1,video_id=1,width=320,height=240,first_frame=0,
        last_frame=249,controls=controls,checks=checks,max_error_m=.001,coordinate_frame="local XY",
        reviewer_id="R",reason="synthetic control survey",fixed_camera_planar_confirmed=True)|kw))


def test_affine():
    spec=specification()
    fitted=fit_calibration(spec)
    assert fitted.project(100,50)==pytest.approx((10,-5))
    assert fitted.check_rmse_m<1e-10
    assert len(spec.fingerprint)==64
    assert fitted.project(300,200)==pytest.approx((30,-20))
    with pytest.raises(OutsideCalibration): fitted.project(310,210)


def test_perspective():
    def p(x,y):
        d=1+.003*y
        return L(x,y,(.1*x+1)/d,(.1*y-3)/d)
    spec=specification(controls=tuple(p(x,y) for x,y in [(0,0),(300,0),(300,200),(0,200),(150,100)]),
                       checks=tuple(p(x,y) for x,y in [(30,30),(250,45),(150,150)]))
    f=fit_calibration(spec)
    assert f.project(200,100)==pytest.approx((21/1.3,7/1.3))


def test_independent_check_rejects_bad_fit():
    s=specification()
    with pytest.raises(ValueError,match="tolerance"):
        fit_calibration(replace(s,checks=(replace(s.checks[0],ground_x_m=99),*s.checks[1:])))


def test_check_outside_hull():
    s=specification()
    with pytest.raises(ValueError,match="inside"):
        fit_calibration(replace(s,checks=(L(310,30,31,-3),*s.checks[1:])))


def test_degenerate_controls():
    with pytest.raises(ValueError,match="Collinear"):
        fit_calibration(specification(controls=tuple(L(x,0,x/10,0) for x in (0,10,20,30))))


def test_collinear_checks():
    with pytest.raises(ValueError,match="Collinear"):
        fit_calibration(specification(checks=tuple(L(x,10,x/10,-1) for x in (10,20,30))))


@pytest.mark.parametrize("kw",[{"project_id":True},{"video_id":0},{"width":0},{"height":False},
    {"first_frame":-1},{"last_frame":-1},{"fixed_camera_planar_confirmed":False},{"max_error_m":0},
    {"max_error_m":float("nan")},{"coordinate_frame":""},{"reviewer_id":""},{"reason":""},
    {"controls":()},{"checks":()},{"controls":(L(0,0,0,0),)*4}])
def test_bad_specs(kw):
    with pytest.raises(ValueError): specification(**kw)


@pytest.mark.parametrize("kw",[{"pixel_x":-1},{"pixel_y":float("inf")},{"ground_x_m":True},
    {"ground_y_m":float("nan")},{"ground_x_m":1e13}])
def test_bad_landmarks(kw):
    with pytest.raises(ValueError): L(**(dict(pixel_x=0,pixel_y=0,ground_x_m=0,ground_y_m=0)|kw))


def test_schema_and_hash():
    spec=specification()
    payload=json.loads(json.dumps({"schema":"ubaas-ground-plane-v1",**asdict(spec)}))
    parsed=calibration_from_dict(payload)
    assert parsed==spec and parsed.fingerprint==spec.fingerprint
    assert replace(spec,max_error_m=.002).fingerprint!=spec.fingerprint
    with pytest.raises(ValueError): calibration_from_dict(payload|{"matrix":[]})
    with pytest.raises(ValueError): calibration_from_dict(payload|{"schema":"unknown"})


def test_forged_crossing_horizon():
    # A true homography with w=x-150 crosses the landmark hull.
    def p(x,y):
        return L(x,y,x/(x-150),y/(x-150))
    spec=specification(controls=tuple(p(x,y) for x,y in ((0,0),(300,0),(300,200),(0,200))),
                        checks=tuple(p(x,y) for x,y in ((30,30),(250,45),(100,150))))
    with pytest.raises(ValueError,match="horizon"): fit_calibration(spec)
