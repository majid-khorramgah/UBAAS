import pytest
from src.gui.design_system import Theme, LIGHT, DARK, Palette, palette_for, contrast, stylesheet, WORKSPACES

@pytest.mark.parametrize('theme,dark,expected',[(Theme.LIGHT,True,LIGHT),(Theme.DARK,False,DARK),(Theme.SYSTEM,True,DARK),(Theme.SYSTEM,False,LIGHT)])
def test_theme(theme,dark,expected):
    assert palette_for(theme,system_dark=dark)==expected

@pytest.mark.parametrize('p',[LIGHT,DARK])
def test_contrast(p):
    for a,b in [(p.text,p.background),(p.text,p.panel),(p.muted,p.background),(p.muted,p.panel),(p.accent_text,p.accent)]:
        assert contrast(a,b)>=4.5

@pytest.mark.parametrize('scale',[85,100,150])
def test_style(scale):
    s=stylesheet(DARK,scale=scale)
    assert '#ubaasWorkspace' in s and ':focus' in s and ':disabled' in s

@pytest.mark.parametrize('scale',[True,84,151,100.0])
def test_invalid_scale(scale):
    with pytest.raises(ValueError): stylesheet(LIGHT,scale=scale)

def test_invalid_palette():
    with pytest.raises(ValueError): Palette(*(['red']*9))

def test_invalid_theme():
    with pytest.raises(ValueError): palette_for('dark')

def test_workspaces():
    assert len(set(WORKSPACES))==6
