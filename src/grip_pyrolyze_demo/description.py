"""Scoped description text and its GRIP-derived outputs."""

import re

from grip_core import GripContext, create_atom_value_tap, create_function_tap

from .grips import DemoGrips


INITIAL_DESCRIPTION = "EDIT THIS SENTENCE IN THE MIDDLE"


def configure_description(home: GripContext):
    grips = DemoGrips
    text_tap = create_atom_value_tap(grips.DESCRIPTION, initial=INITIAL_DESCRIPTION)

    def compute(_context):
        text = derived.get_home_param_value(grips.DESCRIPTION) or ""
        words = len(text.split())
        characters = len(text)
        return {
            grips.DESCRIPTION_SLUG: re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-"),
            grips.DESCRIPTION_STATS: (
                f"{words} {'word' if words == 1 else 'words'} · "
                f"{characters} {'character' if characters == 1 else 'characters'}"
            ),
        }

    derived = create_function_tap(
        provides=[grips.DESCRIPTION_SLUG, grips.DESCRIPTION_STATS],
        home_param_grips=[grips.DESCRIPTION],
        compute=compute,
    )
    home.register_tap(text_tap)
    home.register_tap(derived)
    return text_tap
