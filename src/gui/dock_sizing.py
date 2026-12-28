"""Portable initial dock size policy; native Qt clamps to available space."""


def recommended_dock_sizes(width, height):
    """Return preferred side width and bottom height in logical pixels."""
    return (max(180, min(340, round(width * .20))),
            max(180, min(340, round(height * .31))))
