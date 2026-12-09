#@pyrolyze
"""Night Sky Planner: plan one observing night with native AppKit controls.

Every control is a retained native widget; the sky model is recomputed from a
handful of ``use_state`` values on each render and flows back into the same
widgets in place:

    date picker ──┬─> moon phase ─> glare level ──┐
    site popup ───┤                               ├─> per-target visibility (relevancy)
                  └─> dark window ─> progress ────┤   and tonight's plan ordering
    filter ───────────────────────────────────────┘
    token field ─> keyed target boxes (appear / disappear by name)
    rating stars ─> plan ordering
    az dial + alt slider ─> "in view" titles; Slew buttons animate them
    stepper x sub-exposure ─> integration time ─> discrete fill vs the dark window
    night switch + colour well ─> paragraph colours
"""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache, partial
from pathlib import Path

import AppKit
from pyrolyze.api import keyed, mount, pyrolyze, use_memo, use_state
from pyrolyze_appkit.generated_library import AppKitUiLibrary as AK

from .astro import (
    FILTERS, MOON_SENSITIVITY, SITE_NAMES, MoonState, Site, best_moment, catalog_hint, compass,
    dark_window, find_target, moon_state, night_anchor, separation, sight, site_named, sun_altitude,
    zone_label,
)
from .services import PlannerServices, SlewDriver

DEFAULT_TARGETS = ('M42', 'Saturn', 'NGC 5139', 'M31')
DEFAULT_RATINGS = {'M42': 5.0, 'Saturn': 4.0, 'NGC 5139': 3.0, 'M31': 2.0}
SUB_EXPOSURES = ('30 s', '60 s', '120 s', '300 s')
PARK = (0.0, 90.0)
IN_VIEW_DEGREES = 1.5
NIGHT_TINT = '#FF453A'


# -- view tagging and native setup (on_mount callbacks) ----------------------------

def _tag_view(name: str, view: object) -> None:
    view.setIdentifier_(name)


def _stretchy_view(name: str, view: object) -> None:
    view.setIdentifier_(name)
    view.setContentHuggingPriority_forOrientation_(1.0, AppKit.NSLayoutConstraintOrientationHorizontal)


@lru_cache(maxsize=None)
def stretchy(name: str):
    """Like ``tag``, and lets the view grow wider than its content (boxes in edge-to-edge columns)."""
    return partial(_stretchy_view, name)


@lru_cache(maxsize=None)
def tag(name: str):
    """A stable on_mount callback that names the native view (tests find it by name)."""
    return partial(_tag_view, name)


def _setup_root(view: object) -> None:
    view.setIdentifier_('root')
    view.setEdgeInsets_(AppKit.NSEdgeInsets(14.0, 18.0, 14.0, 18.0))
    view.setAlignment_(AppKit.NSLayoutAttributeNotAnAttribute)
    view.setDistribution_(AppKit.NSStackViewDistributionFill)


def _fill_width(view: object) -> None:
    """A column inside a box: children start at the leading edge, and the column itself
    is willing to grow so the box can fill the space it is given."""
    view.setAlignment_(AppKit.NSLayoutAttributeLeading)
    view.setHuggingPriority_forOrientation_(1.0, AppKit.NSLayoutConstraintOrientationHorizontal)


def _edge_to_edge(view: object) -> None:
    """A column with no alignment: its weak edge constraints stretch low-hugging children
    (the boxes and the token field) across the full width."""
    view.setAlignment_(AppKit.NSLayoutAttributeNotAnAttribute)
    view.setHuggingPriority_forOrientation_(1.0, AppKit.NSLayoutConstraintOrientationHorizontal)


def _named_fill_row(name: str, view: object) -> None:
    view.setIdentifier_(name)
    _fill_row(view)


def _snug_column(view: object) -> None:
    """Edge-to-edge children, but the column itself hugs them so free width goes elsewhere."""
    view.setAlignment_(AppKit.NSLayoutAttributeNotAnAttribute)
    view.setHuggingPriority_forOrientation_(700.0, AppKit.NSLayoutConstraintOrientationHorizontal)


def _fill_row(view: object) -> None:
    """A row that is happy to grow wider than its content, so it fills its column."""
    view.setHuggingPriority_forOrientation_(1.0, AppKit.NSLayoutConstraintOrientationHorizontal)
    view.setDistribution_(AppKit.NSStackViewDistributionFill)


def _setup_top_aligned_row(name: str, view: object) -> None:
    view.setIdentifier_(name)
    view.setAlignment_(AppKit.NSLayoutAttributeTop)
    view.setDistribution_(AppKit.NSStackViewDistributionFill)
    # A stack's own hugging (not content hugging) decides whether it grows past its
    # children, so the stretch mount alone cannot widen a nested stack.
    view.setHuggingPriority_forOrientation_(1.0, AppKit.NSLayoutConstraintOrientationHorizontal)
    view.setHuggingPriority_forOrientation_(1.0, AppKit.NSLayoutConstraintOrientationVertical)


def _setup_dial(view: object) -> None:
    view.setIdentifier_('scope:azimuth')
    view.setControlSize_(AppKit.NSControlSizeLarge)


# -- handlers (module level so each render passes plain partials) -----------------------

def _set_targets(set_targets, tokens: tuple[str, ...]) -> None:
    set_targets(tuple(dict.fromkeys(token.strip() for token in tokens if token.strip())))


def _rate(set_ratings, name: str, value: float) -> None:
    set_ratings(lambda ratings: {**ratings, name: round(value)})


def _point(driver: SlewDriver, set_pointing, set_slewing, axis: int, value: float) -> None:
    """The user grabbed a pointing control: stop any slew and follow the hand."""
    driver.cancel()
    set_slewing(None)
    if axis == 0:
        set_pointing(lambda current: (round(value, 2), current[1]))
    else:
        set_pointing(lambda current: (current[0], round(value, 2)))


def _slew(driver: SlewDriver, origin, set_pointing, set_slewing, name: str, goal) -> None:
    set_slewing(name)
    driver.start(origin, goal, set_pointing, partial(set_slewing, None))


def _toggle_night(set_night, notify, enabled: bool) -> None:
    set_night(enabled)
    notify(enabled)


def _navigate(set_base, folder: str, clicked: str) -> None:
    """A breadcrumb click: the night folder itself stays, anything above becomes the base."""
    if clicked and clicked != folder:
        set_base(clicked)


def _choose(set_base, choose_folder, base: str) -> None:
    chosen = choose_folder(base)
    if chosen:
        set_base(chosen)


def _sub_seconds(label: str) -> int:
    return int(label.split()[0])


# -- derived text --------------------------------------------------------------------

def moon_text(moon: MoonState) -> str:
    where = (f'up at {moon.altitude:.0f}° {compass(moon.azimuth)}' if moon.altitude > 0.0
             else 'below the horizon')
    return f'{moon.phase_name} · {moon.illumination:.0%} lit · {where}'


def sun_text(moment: datetime, site: Site) -> str:
    sun = sun_altitude(moment, site)
    if sun <= -18.0:
        state = 'fully dark'
    elif sun <= -12.0:
        state = 'astronomical twilight'
    elif sun <= 0.0:
        state = 'twilight: too bright'
    else:
        state = 'daytime'
    return f'Sun {sun:+.0f}° at {moment:%H:%M} {zone_label(moment, site)} — {state}'


def integration_text(count: int, sub_seconds: int, filter_name: str, dark_hours: float) -> str:
    minutes = count * sub_seconds // 60
    return (f'{count} × {sub_seconds} s {filter_name} = {minutes // 60} h {minutes % 60:02d} m '
            f'of {dark_hours:.1f} h dark')


def nearest_text(known, moment: datetime, site: Site, filter_name: str, moon: MoonState, pointing) -> str:
    offsets = []
    for name in known:
        seen = sight(find_target(name), moment, site, filter_name, moon)
        offsets.append((separation(seen.altitude, seen.azimuth, pointing[1], pointing[0]), name))
    if not offsets:
        return 'Point the dial at a target, or press Slew.'
    offset, closest = min(offsets)
    return f'Nearest target: {closest}, {offset:.1f}° away'


def plan_rows(moment: datetime, site_name: str, targets: tuple[str, ...], filter_name: str):
    """(name, best moment, altitude, visibility) per known target, for the plan."""
    site = site_named(site_name)
    anchor = night_anchor(moment)
    window = dark_window(anchor, site)
    rows = []
    for name in targets:
        target = find_target(name)
        if target is None:
            continue
        best, alt = best_moment(target, window, anchor, site)
        visibility = sight(target, best, site, filter_name).visibility
        rows.append((name, best, alt, visibility))
    return tuple(rows)


def plan_text(rows, ratings) -> str:
    if not rows:
        return 'Add targets above to build a plan.'
    ranked = sorted(rows, key=lambda row: -row[3] * (0.2 + ratings.get(row[0], 0) / 5.0))
    parts = []
    for index, (name, best, alt, visibility) in enumerate(ranked, start=1):
        stars = '★' * int(ratings.get(name, 0)) or '☆'
        if alt <= 0.0:
            parts.append(f'{index}. {name} stays below the horizon')
        else:
            parts.append(f'{index}. {name:<9} best {best:%H:%M}  alt {alt:2.0f}°  vis {visibility:4.0%}  {stars}')
    return '\n'.join(parts)


# -- components -------------------------------------------------------------------------

@pyrolyze
def header(site_name: str, night: bool, tint: str, ink: str | None, set_site_name, on_night, set_tint) -> None:
    with AK.row(spacing=12, on_mount=partial(_named_fill_row, 'header')):
        with mount(AK.mounts.views(stretch=1, hugging=1.0)):
            AK.paragraph(value='Night Sky Planner', style='large_title', color=ink, on_mount=tag('title'))
        AK.paragraph(value='Site', style='caption', color=ink)
        AK.popup(items=SITE_NAMES, selected=site_name, on_select=set_site_name, on_mount=tag('site'))
        AK.paragraph(value='Night vision', style='caption', color=ink)
        AK.switch(checked=night, on_toggle=on_night, on_mount=tag('night'))
        AK.color_well(color=tint, style='minimal', on_change=set_tint, min_width=44.0, on_mount=tag('tint'))


@pyrolyze
def night_panel(moment: datetime, set_moment, site: Site, moon: MoonState, window, ink: str | None) -> None:
    title = f'The night of {night_anchor(moment):%a %d %b %Y}  ·  {site.name} time ({zone_label(moment, site)})'
    with AK.box(title=title, on_mount=tag('night:box')):
        with AK.column(spacing=8, on_mount=_fill_width):
            AK.date_picker(value=moment, style='graphical', elements='datetime', on_change=set_moment,
                           on_mount=tag('night:date'))
            AK.paragraph(value=sun_text(moment, site), color=ink, wrap_width=270.0, on_mount=tag('night:sun'))
            AK.paragraph(value=moon_text(moon), color=ink, wrap_width=270.0, on_mount=tag('night:moon'))
            AK.paragraph(value='Moon glare', style='caption', color=ink)
            AK.level(value=round(moon.glare, 1), max_value=100.0, warning=35.0, critical=65.0,
                     style='continuous', on_mount=tag('night:glare'))
            AK.paragraph(value=window.describe(), color=ink, wrap_width=270.0, on_mount=tag('night:dark'))
            AK.progress(value=round(window.hours, 2), max_value=12.0, style='bar', on_mount=tag('night:darkbar'))


@pyrolyze
def target_card(name: str, moment: datetime, site: Site, moon: MoonState, filter_name: str,
                pointing: tuple[float, float], rating: float, slewing: str | None, ink: str | None,
                on_rate, on_slew) -> None:
    target = find_target(name)
    if target is None:
        with AK.box(title=f'{name}  ·  not in the catalog', on_mount=stretchy(f'card:{name}')):
            AK.paragraph(value=f'Try one of: {catalog_hint(12)}', color=ink, wrap_width=420.0)
    else:
        known_card(name, target, moment, site, moon, filter_name, pointing, rating, slewing, ink, on_rate, on_slew)


@pyrolyze
def known_card(name: str, target, moment: datetime, site: Site, moon: MoonState, filter_name: str,
               pointing: tuple[float, float], rating: float, slewing: str | None, ink: str | None,
               on_rate, on_slew) -> None:
    seen = sight(target, moment, site, filter_name, moon)
    offset = separation(seen.altitude, seen.azimuth, pointing[1], pointing[0])
    in_view = seen.altitude > 0.0 and offset < IN_VIEW_DEGREES
    title = f'{name}  ·  {target.title}' + ('   ⌖ in view' if in_view else '')
    if seen.altitude > 0.0:
        where = f'alt {seen.altitude:.1f}°  az {seen.azimuth:.1f}° {compass(seen.azimuth)}'
    else:
        where = f'below the horizon ({seen.altitude:.0f}°)'
    detail = f'{where}\n{offset:.1f}° from the scope · {seen.moon_distance:.0f}° from the Moon'
    with AK.box(title=title, on_mount=stretchy(f'card:{name}')):
        with AK.row(spacing=12, on_mount=_fill_row):
            with mount(AK.mounts.views(stretch=1, hugging=1.0)):
                AK.paragraph(value=detail, color=ink, wrap_width=600.0, min_width=300.0, on_mount=tag(f'card:{name}:where'))
            with AK.column(spacing=2):
                AK.paragraph(value=f'visibility {seen.visibility:.0%}', style='caption', color=ink)
                AK.level(value=round(seen.visibility, 3), max_value=1.0, style='relevancy', min_width=90.0,
                         on_mount=tag(f'card:{name}:visibility'))
            with AK.column(spacing=2):
                AK.paragraph(value='interest', style='caption', color=ink)
                AK.level(value=rating, max_value=5.0, style='rating', editable=True, on_change=on_rate,
                         on_mount=tag(f'card:{name}:rating'))
            AK.button(title='Slewing…' if slewing == name else 'Slew',
                      enabled=seen.altitude > 0.0 and slewing is None and not in_view,
                      on_click=partial(on_slew, name, (round(seen.azimuth, 2), round(seen.altitude, 2))),
                      on_mount=tag(f'card:{name}:slew'))


@pyrolyze
def telescope_panel(pointing: tuple[float, float], slewing: str | None, nearest: str, ink: str | None,
                    on_azimuth, on_altitude, on_park) -> None:
    azimuth, altitude = pointing
    with AK.box(title='Telescope', on_mount=stretchy('scope:box')):
        with AK.column(spacing=8, on_mount=_fill_width):
            with AK.row(spacing=14):
                AK.slider(value=azimuth, min_value=0.0, max_value=360.0, circular=True, on_change=on_azimuth,
                          on_mount=_setup_dial)
                AK.slider(value=altitude, min_value=0.0, max_value=90.0, vertical=True, tick_marks=7,
                          min_height=110.0, on_change=on_altitude, on_mount=tag('scope:altitude'))
                with mount(AK.mounts.views(stretch=1, hugging=1.0)):
                    AK.paragraph(value=f'Az {azimuth:5.1f}° {compass(azimuth)}\nAlt {altitude:4.1f}°',
                                 style='monospaced', color=ink, on_mount=tag('scope:readout'))
            if slewing is not None:
                with AK.row(spacing=8, on_mount=tag('scope:slewing')):
                    AK.progress(style='spinner', on_mount=tag('scope:spinner'))
                    AK.paragraph(value=f'Slewing to {slewing}…', color=ink)
            else:
                AK.paragraph(value=nearest, color=ink, wrap_width=250.0, on_mount=tag('scope:nearest'))
            AK.button(title='Park', enabled=slewing is None and pointing != PARK, on_click=on_park,
                      on_mount=tag('scope:park'))


@pyrolyze
def capture_panel(filter_index: int, set_filter_index, exposures: float, set_exposures, sub_label: str,
                  set_sub_label, folder: str, frame_name: str, dark_hours: float, ink: str | None,
                  on_navigate, on_choose) -> None:
    filter_name = FILTERS[filter_index]
    count = int(exposures)
    sub_seconds = _sub_seconds(sub_label)
    hours = count * sub_seconds / 3600.0
    fill = 10.0 if dark_hours <= 0.0 else min(10.0, round(10.0 * hours / dark_hours, 2))
    with AK.box(title='Capture plan', on_mount=stretchy('capture:box')):
        with AK.column(spacing=8, on_mount=_fill_width):
            AK.segmented(labels=FILTERS, selected=filter_index, on_select=set_filter_index,
                         on_mount=tag('capture:filter'))
            AK.paragraph(value=f'{filter_name} moonlight sensitivity {MOON_SENSITIVITY[filter_name]:.0%}',
                         style='caption', color=ink, on_mount=tag('capture:sensitivity'))
            with AK.row(spacing=8):
                AK.stepper(value=exposures, min_value=1.0, max_value=400.0, increment=5.0, on_change=set_exposures,
                           on_mount=tag('capture:count'))
                AK.paragraph(value=f'{count} ×', color=ink)
                AK.popup(items=SUB_EXPOSURES, selected=sub_label, on_select=set_sub_label,
                         on_mount=tag('capture:sub'))
            AK.paragraph(value=integration_text(count, sub_seconds, filter_name, dark_hours), color=ink,
                         wrap_width=250.0, on_mount=tag('capture:total'))
            AK.level(value=fill, max_value=10.0, warning=8.0, critical=10.0, style='discrete',
                     on_mount=tag('capture:fill'))
            AK.paragraph(value='Capture folder', style='caption', color=ink)
            AK.path_control(path=folder, on_select=on_navigate, min_width=220.0, max_width=320.0, on_mount=tag('capture:path'))
            with AK.row(spacing=8):
                AK.button(title='Choose…', on_click=on_choose, on_mount=tag('capture:choose'))
                with mount(AK.mounts.views(stretch=1, hugging=1.0)):
                    AK.paragraph(value=frame_name, style='monospaced', color=ink, on_mount=tag('capture:frame'))


@pyrolyze
def observatory(services: PlannerServices) -> None:
    moment, set_moment = use_state(services.now())
    site_name, set_site_name = use_state(SITE_NAMES[0])
    targets, set_targets = use_state(DEFAULT_TARGETS)
    ratings, set_ratings = use_state(DEFAULT_RATINGS)
    pointing, set_pointing = use_state((180.0, 45.0))
    slewing, set_slewing = use_state(None)
    filter_index, set_filter_index = use_state(0)
    exposures, set_exposures = use_state(40.0)
    sub_label, set_sub_label = use_state('120 s')
    night, set_night = use_state(False)
    tint, set_tint = use_state(NIGHT_TINT)
    capture_base, set_capture_base = use_state(services.capture_base)
    driver = use_memo(lambda: SlewDriver(services), deps=())

    site = site_named(site_name)
    anchor = night_anchor(moment)
    window = use_memo(lambda: dark_window(anchor, site), deps=(anchor, site_name))
    moon = moon_state(moment, site)
    filter_name = FILTERS[filter_index]
    rows = use_memo(lambda: plan_rows(moment, site_name, targets, filter_name),
                    deps=(anchor, site_name, targets, filter_name))
    ink = tint if night else None
    known = tuple(name for name in targets if find_target(name) is not None)
    nearest = nearest_text(known, moment, site, filter_name, moon, pointing)
    folder = str(Path(capture_base) / f'{anchor:%Y-%m-%d}')
    lead = known[0].replace(' ', '') if known else 'frame'
    frame_name = f'{lead}_{filter_name}_{int(exposures):03d}.fits'
    on_azimuth = partial(_point, driver, set_pointing, set_slewing, 0)
    on_altitude = partial(_point, driver, set_pointing, set_slewing, 1)
    on_slew = partial(_slew, driver, pointing, set_pointing, set_slewing)

    with AK.column(spacing=12, on_mount=_setup_root):
        header(site_name, night, tint, ink, set_site_name,
               partial(_toggle_night, set_night, services.on_night_mode), set_tint)
        with mount(AK.mounts.views(stretch=1, hugging=1.0)):
            with AK.row(spacing=14, on_mount=partial(_setup_top_aligned_row, 'main')):
                night_panel(moment, set_moment, site, moon, window, ink)
                with mount(AK.mounts.views(stretch=1, hugging=1.0)):
                    with AK.column(spacing=8, on_mount=_edge_to_edge):
                        AK.token_field(tokens=targets, placeholder=f'Targets, e.g. {catalog_hint(6)}',
                                       on_change=partial(_set_targets, set_targets), on_mount=tag('targets'))
                        for name in keyed(targets, key=lambda item: item):
                            target_card(name, moment, site, moon, filter_name, pointing,
                                        float(ratings.get(name, 0)), slewing, ink,
                                        partial(_rate, set_ratings, name), on_slew)
                        with AK.box(title='Tonight’s plan  ·  interest × visibility at each target’s best hour',
                                    on_mount=stretchy('plan:box')):
                            AK.paragraph(value=plan_text(rows, ratings), style='monospaced', color=ink,
                                         on_mount=tag('plan'))
                with AK.column(spacing=10, min_width=300.0, on_mount=_snug_column):
                    telescope_panel(pointing, slewing, nearest, ink, on_azimuth, on_altitude,
                                    partial(on_slew, 'the park position', PARK))
                    capture_panel(filter_index, set_filter_index, exposures, set_exposures, sub_label,
                                  set_sub_label, folder, frame_name, window.hours, ink,
                                  partial(_navigate, set_capture_base, folder),
                                  partial(_choose, set_capture_base, services.choose_folder, capture_base))
