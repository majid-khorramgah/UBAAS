from types import SimpleNamespace as N
import pytest
from src.tracking.comparison import parameter_grid, rank_trials
from src.tracking.exceptions import TrackerConfigurationError


def test_grid():
    assert len(parameter_grid('bytetrack',{'track_buffer':[10,30],'match_thresh':[.7,.8]}))==4
    assert parameter_grid('botsort',{})[0].gmc_method=='none'
    assert parameter_grid('bytetrack',{})[0].emit_lifecycle


@pytest.mark.parametrize('axes',[{'bad':[1]},{'track_buffer':[]},{'track_buffer':list(range(1,130))},{'track_buffer':[0]}])
def test_invalid(axes):
    with pytest.raises((ValueError, TrackerConfigurationError)):
        parameter_grid('bytetrack',axes)


def report(h,i):
    return N(metrics=N(overall=N(hota=N(hota=h),identity=N(idf1=i))))


def test_rank():
    rows=rank_trials([[report(.5,.8),report(.7,.8)],[report(.6,.9),report(.6,.9)]])
    assert rows[0]['trial_index']==1


def test_tie():
    assert rank_trials([[report(.5,.5)],[report(.5,.5)]])[0]['trial_index']==0


def test_empty():
    with pytest.raises((ValueError, TrackerConfigurationError)):
        rank_trials([[]])
