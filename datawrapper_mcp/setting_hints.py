"""Better suggestions for settings that agents commonly get wrong.

The library suggests the setting spelled most like the unknown one, which can
point the wrong way: "source" is closest to "source_url", but almost always
means "source_name". This list is checked first.
"""

from collections.abc import Collection

RENAMES: dict[str, tuple[str, ...]] = {
    "source": ("source_name",),
    "subtitle": ("intro",),
    "description": ("intro",),
    # Charts without this setting format their value axis with one of these.
    "axis_label_format": ("y_grid_format", "y_format"),
}
"""Common wrong names, each with the settings it may stand for, best first."""

ADVICE: dict[str, str] = {
    "axes": (
        "There is no setting for axis titles. Say what the numbers show in 'intro'."
    ),
}
"""Common wrong names that no single setting replaces, with what to do instead."""


def setting_hint(name: str, settings: Collection[str]) -> str | None:
    """Say what to use in place of a setting a chart does not have.

    Args:
        name: The unknown name, with hyphens or underscores.
        settings: The names of the chart's real settings.

    Returns:
        A sentence to add after saying the setting is unknown, or None when
        there is nothing better than the closest spelling.

    Examples:
        >>> setting_hint("source", {"source_name", "source_url"})
        "Did you mean 'source_name'?"
        >>> setting_hint("sort_bar", {"sort_bars"}) is None
        True
    """
    plain = name.replace("-", "_").lower()
    if plain in ADVICE:
        return ADVICE[plain]
    for setting in RENAMES.get(plain, ()):
        if setting in settings:
            return f"Did you mean '{setting}'?"
    return None
