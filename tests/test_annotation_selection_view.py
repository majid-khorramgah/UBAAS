"""Offscreen Qt interaction tests, using real widgets and a synthetic catalogue."""
import pytest
from src.gui.annotation_selection import AnnotationSelectionPanel
from scripts.demo_annotation_selection import synthetic_catalog
from src.annotation import SelectionMode

@pytest.fixture
def panel(qtbot):
    p=AnnotationSelectionPanel()
    qtbot.addWidget(p);p.set_catalog(synthetic_catalog(10));p.show()
    return p

def test_initial_no_implicit_selection(panel):
    assert panel.selection is None and not panel.apply_button.isEnabled()

def test_explicit_subject_apply(panel,qtbot):
    panel.subject_combo.setCurrentIndex(1)
    assert panel.selection is None and panel.apply_button.isEnabled()
    with qtbot.waitSignal(panel.selection_changed,timeout=1000) as signal:
        panel.apply_button.click()
    assert signal.args[0].subject_id==1
    assert panel.selection.mode is SelectionMode.SUBJECT

def test_track_identity_and_unassigned(panel,qtbot):
    panel.mode_combo.setCurrentIndex(1)
    panel.track_combo.setCurrentIndex(1);panel.apply_button.click()
    assert panel.selection.subject_id==1 and panel.selection.track_id==101
    panel.track_combo.setCurrentIndex(3)
    assert panel.selection is None
    panel.apply_button.click()
    assert panel.selection.subject_id is None and panel.selection.track_id==103

def test_multi_selection_minimum(panel):
    panel.mode_combo.setCurrentIndex(2)
    panel.participant_list.item(0).setSelected(True)
    assert not panel.apply_button.isEnabled()
    panel.participant_list.item(2).setSelected(True)
    panel.apply_button.click()
    assert panel.selection.participant_ids==(1,3)

def test_reload_invalidation(panel,qtbot):
    panel.subject_combo.setCurrentIndex(1);panel.apply_button.click()
    with qtbot.waitSignal(panel.selection_changed,timeout=1000) as signal:
        panel.set_catalog(synthetic_catalog(50))
    assert signal.args==[None]
    assert panel.selection is None and not panel.apply_button.isEnabled()
    assert panel.track_combo.count()==2

def test_mode_switch_and_clear(panel):
    panel.subject_combo.setCurrentIndex(1);panel.apply_button.click()
    panel.mode_combo.setCurrentIndex(1)
    assert panel.selection is None and not panel.apply_button.isEnabled()
    panel.track_combo.setCurrentIndex(1);panel.apply_button.click()
    panel.clear_button.click()
    assert panel.selection is None and not panel.apply_button.isEnabled()

def test_reload_requests_fresh_catalogue(panel,qtbot):
    panel.subject_combo.setCurrentIndex(1);panel.apply_button.click()
    with qtbot.waitSignal(panel.refresh_requested,timeout=1000):
        panel.refresh_button.click()
    assert panel.catalog is None and panel.selection is None
