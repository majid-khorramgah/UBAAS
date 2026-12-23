from dataclasses import replace
import pytest
from src.annotation.ethogram import EthogramDefinition, overlap_conflict


def spec():
    return EthogramDefinition('WALK', 'Walking', 'Visible steps', 'MOVEMENT', 'BODY_STATE', shortcut='w')


def test_normalization():
    assert spec().shortcut == 'W'
    assert replace(spec(), color='#aabbcc').color == '#AABBCC'


@pytest.mark.parametrize('fields', [{'code':'walk'}, {'name':' '}, {'definition':''}, {'dimension':'bad group'}, {'exclusive_group':''}, {'color':'red'}, {'shortcut':'Ctrl+W'}, {'is_active':1}])
def test_invalid(fields):
    with pytest.raises(ValueError):
        replace(spec(), **fields)


def test_parallel_behaviours():
    phone = replace(spec(), code='PHONE', dimension='ACTIVITY', exclusive_group=None)
    assert not overlap_conflict(spec(), phone)
    assert overlap_conflict(spec(), replace(spec(), code='SIT'))
    assert not overlap_conflict(spec(), spec())
