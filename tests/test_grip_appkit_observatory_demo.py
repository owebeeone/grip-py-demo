"""Native tests of the Night Sky Planner (AppKit showcase).

Each test mounts the compiled Pyrolyze UI in a real AppKit window, drives the
retained native controls the way a user would (set a value, then send the
control's action), checks that derived state flowed back into the same
widgets, and closes the window. The slew timer is replaced by a manual
scheduler so animations run deterministically.
"""

from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import subprocess
import sys
import textwrap

import pytest

pytestmark = pytest.mark.skipif(sys.platform != 'darwin', reason='native AppKit')

SRC = Path(__file__).resolve().parents[1] / 'src'


# Date-picker values are wall time at the chosen site (Siding Spring by
# default), so these are the same instants whatever the computer's time zone.
NEW_MOON_NIGHT = datetime(2026, 12, 10, 23, 0)
FULL_MOON_NIGHT = datetime(2026, 12, 24, 23, 0)


class ManualScheduler:
    def __init__(self):
        self.pending = []

    def __call__(self, delay, callback):
        self.pending.append((delay, callback))

    def run(self, count=None):
        """Run the earliest ``count`` frames (all of them by default)."""
        self.pending.sort(key=lambda item: item[0])
        batch = self.pending if count is None else self.pending[:count]
        self.pending = [] if count is None else self.pending[count:]
        for _delay, callback in batch:
            callback()


class Planner:
    def __init__(self, now=NEW_MOON_NIGHT):
        import pyrolyze  # noqa: F401  (compiler hook)
        from grip_appkit_observatory_demo.main import build_root
        from grip_appkit_observatory_demo.services import PlannerServices

        self.scheduler = ManualScheduler()
        self.night_calls = []
        self.errors = []
        self.services = PlannerServices(now=lambda: now, schedule=self.scheduler,
                                        capture_base='/Astro', on_night_mode=self.night_calls.append)
        self.root = build_root(self.services, post=lambda callback: callback(), report_error=self.errors.append)

    def find(self, name, view=None):
        view = self.root.view if view is None else view
        if view.identifier() == name:
            return view
        for child in view.subviews():
            found = self.find(name, child)
            if found is not None:
                return found
        return None

    def get(self, name):
        view = self.find(name)
        assert view is not None, f'no view named {name!r}'
        return view

    def text(self, name):
        return str(self.get(name).stringValue())

    def cards(self):
        column = self.get('targets').superview()
        return [str(view.identifier()) for view in column.arrangedSubviews()
                if str(view.identifier() or '').startswith('card:')]

    def close(self):
        self.root.close()


def fire(native):
    native.sendAction_to_(native.action(), native.target())


@pytest.fixture
def planner():
    planner = Planner()
    try:
        yield planner
    finally:
        planner.close()
    assert not planner.root.host.engine.controllers
    assert planner.errors == []


def test_initial_scene_shows_the_night_targets_and_plan(planner):
    assert planner.cards() == ['card:M42', 'card:Saturn', 'card:NGC 5139', 'card:M31']
    assert planner.get('card:M42').title().startswith('M42  ·  Orion Nebula')
    assert 'New Moon' in planner.text('night:moon')
    assert planner.text('night:dark').startswith('Astronomical dark')
    assert planner.get('night:darkbar').doubleValue() > 4.0
    assert len(planner.text('plan').splitlines()) == 4
    assert planner.get('capture:path').URL().path() == '/Astro/2026-12-10'
    assert planner.text('capture:frame') == 'M42_L_040.fits'


def test_date_picker_drives_moon_glare_and_visibility_in_place(planner):
    picker, glare = planner.get('night:date'), planner.get('night:glare')
    saturn = planner.get('card:Saturn:visibility')
    new_glare, new_visibility = glare.doubleValue(), saturn.doubleValue()
    from Foundation import NSDate

    picker.setDateValue_(NSDate.dateWithTimeIntervalSince1970_(FULL_MOON_NIGHT.timestamp()))
    fire(picker)
    assert planner.get('night:date') is picker and planner.get('night:glare') is glare
    assert planner.get('card:Saturn:visibility') is saturn
    assert 'Full Moon' in planner.text('night:moon') or 'Gibbous' in planner.text('night:moon')
    assert glare.doubleValue() > new_glare + 30.0
    assert saturn.doubleValue() < new_visibility
    assert planner.get('card:M42').title().startswith('M42')
    assert planner.get('capture:path').URL().path() == '/Astro/2026-12-24'


def test_ha_filter_cuts_through_moonlight():
    planner = Planner(now=FULL_MOON_NIGHT)
    try:
        saturn = planner.get('card:Saturn:visibility')
        broadband = saturn.doubleValue()
        assert broadband > 0.0
        segmented = planner.get('capture:filter')
        segmented.setSelectedSegment_(4)
        fire(segmented)
        assert planner.get('card:Saturn:visibility') is saturn
        assert saturn.doubleValue() > broadband
        assert planner.text('capture:sensitivity') == 'Ha moonlight sensitivity 20%'
        assert planner.text('capture:frame') == 'M42_Ha_040.fits'
    finally:
        planner.close()
    assert planner.errors == []


def test_token_field_adds_and_removes_keyed_target_boxes(planner):
    tokens = planner.get('targets')
    m42 = planner.get('card:M42')
    tokens.setObjectValue_(['M42', 'Jupiter', 'Vulcan', 'M42'])
    fire(tokens)
    assert planner.cards() == ['card:M42', 'card:Jupiter', 'card:Vulcan']
    assert planner.get('card:M42') is m42          # retained by key
    assert 'not in the catalog' in planner.get('card:Vulcan').title()
    assert list(tokens.objectValue()) == ['M42', 'Jupiter', 'Vulcan']   # duplicate removed by state
    assert len(planner.text('plan').splitlines()) == 2
    tokens.setObjectValue_([])
    fire(tokens)
    assert planner.cards() == []
    assert planner.text('plan') == 'Add targets above to build a plan.'
    assert planner.text('scope:nearest') == 'Point the dial at a target, or press Slew.'
    assert planner.text('capture:frame') == 'frame_L_040.fits'


def test_star_ratings_reorder_the_plan(planner):
    assert planner.text('plan').splitlines()[0].startswith('1. M42')
    m42, m31 = planner.get('card:M42:rating'), planner.get('card:M31:rating')
    m42.setDoubleValue_(0.0)
    fire(m42)
    m31.setDoubleValue_(5.0)
    fire(m31)
    assert planner.get('card:M42:rating') is m42 and m42.doubleValue() == 0.0
    assert m31.doubleValue() == 5.0
    assert planner.text('plan').splitlines()[-1].startswith('4. M42')


def test_slew_animates_pointing_with_a_spinner_until_on_target(planner):
    dial, altitude = planner.get('scope:azimuth'), planner.get('scope:altitude')
    assert planner.find('scope:spinner') is None
    slew = planner.get('card:M42:slew')
    fire(slew)
    assert planner.get('scope:spinner') is not None
    assert planner.text('scope:readout').startswith('Az 180.0')
    assert slew.title() == 'Slewing…' and not slew.isEnabled()
    assert not planner.get('card:Saturn:slew').isEnabled()
    assert not planner.get('scope:park').isEnabled()
    planner.scheduler.run(3)
    mid_azimuth = dial.doubleValue()
    assert mid_azimuth != 180.0
    planner.scheduler.run()
    assert planner.find('scope:spinner') is None
    assert planner.get('scope:azimuth') is dial and planner.get('scope:altitude') is altitude
    assert 'in view' in planner.get('card:M42').title()
    assert planner.text('scope:nearest') == 'Nearest target: M42, 0.0° away'
    assert slew.title() == 'Slew' and not slew.isEnabled()      # already in view
    assert planner.get('scope:park').isEnabled()


def test_grabbing_the_dial_cancels_a_slew(planner):
    dial = planner.get('scope:azimuth')
    fire(planner.get('card:Saturn:slew'))
    planner.scheduler.run(2)
    dial.setDoubleValue_(10.0)
    fire(dial)
    assert planner.find('scope:spinner') is None
    planner.scheduler.run()                       # stale frames do nothing
    assert dial.doubleValue() == 10.0
    assert planner.text('scope:readout').startswith('Az  10.0° N')
    altitude = planner.get('scope:altitude')
    altitude.setDoubleValue_(80.0)
    fire(altitude)
    assert planner.text('scope:readout').endswith('Alt 80.0°')


def test_park_slews_to_the_zenith(planner):
    fire(planner.get('scope:park'))
    status = planner.get('scope:slewing').arrangedSubviews()[1]
    assert str(status.stringValue()) == 'Slewing to the park position…'
    planner.scheduler.run()
    assert planner.get('scope:altitude').doubleValue() == 90.0
    assert not planner.get('scope:park').isEnabled()


def test_exposure_stepper_fills_the_dark_window(planner):
    stepper, fill = planner.get('capture:count'), planner.get('capture:fill')
    before = fill.doubleValue()
    assert 0.0 < before < 8.0
    stepper.setDoubleValue_(200.0)
    fire(stepper)
    assert fill.doubleValue() == 10.0
    assert planner.text('capture:total').startswith('200 × 120 s L = 6 h 40 m')
    sub = planner.get('capture:sub')
    sub.selectItemWithTitle_('30 s')
    fire(sub)
    assert planner.get('capture:fill') is fill and fill.doubleValue() < 10.0
    assert planner.text('capture:frame') == 'M42_L_200.fits'


def test_path_control_breadcrumb_navigates_the_capture_base(planner):
    from Foundation import NSURL

    path = planner.get('capture:path')
    # A breadcrumb click reports the clicked component; model it by its URL.
    path.setURL_(NSURL.fileURLWithPath_('/'))
    fire(path)
    assert planner.get('capture:path') is path
    assert path.URL().path() == '/2026-12-10'


def test_night_mode_recolors_text_with_the_tint(planner):
    from pyrolyze_appkit.native_kinds import color_hex

    moon = planner.get('night:moon')
    switch = planner.get('night')
    switch.setState_(1)
    fire(switch)
    assert planner.night_calls == [True]
    assert color_hex(moon.textColor()) == '#FF453A'
    well = planner.get('tint')
    import AppKit

    well.setColor_(AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(0.0, 1.0, 0.0, 1.0))
    fire(well)
    assert color_hex(moon.textColor()) == '#00FF00'
    assert color_hex(planner.get('card:M42:where').textColor()) == '#00FF00'
    switch.setState_(0)
    fire(switch)
    assert planner.night_calls == [True, False]
    assert moon.textColor() == AppKit.NSColor.labelColor()


def test_site_popup_changes_the_dark_window():
    planner = Planner(now=datetime(2026, 6, 21, 23, 0))
    try:
        popup = planner.get('site')
        popup.selectItemWithTitle_('Greenwich')
        fire(popup)
        assert planner.text('night:dark') == 'No astronomical darkness tonight'
        assert planner.get('night:darkbar').doubleValue() == 0.0
        assert planner.get('capture:fill').doubleValue() == 10.0
    finally:
        planner.close()
    assert planner.errors == []


def test_window_closes_without_leaks():
    import AppKit

    planner = Planner()
    planner.root.show()
    window = planner.root.host.window
    assert window.isVisible()
    planner.close()
    assert not planner.root.host.engine.controllers and not planner.root.host.engine.objects
    assert not any(w.isVisible() and w.title() == 'Night Sky Planner'
                   for w in AppKit.NSApplication.sharedApplication().windows())


def _run_python(code, **env):
    full_env = {**os.environ, **env,
                'PYTHONPATH': os.pathsep.join((str(SRC), os.environ.get('PYTHONPATH', '')))}
    return subprocess.run([sys.executable, '-c', textwrap.dedent(code)], env=full_env,
                          capture_output=True, text=True, timeout=180)


def test_direct_mode_scenario():
    code = f'''
        import sys
        sys.path.insert(0, {str(Path(__file__).parent)!r})
        from test_grip_appkit_observatory_demo import Planner, fire
        planner = Planner()
        try:
            tokens = planner.get('targets')
            tokens.setObjectValue_(['Saturn', 'M45'])
            fire(tokens)
            assert planner.cards() == ['card:Saturn', 'card:M45'], planner.cards()
            fire(planner.get('card:Saturn:slew'))
            planner.scheduler.run()
            assert 'in view' in planner.get('card:Saturn').title()
            assert planner.errors == []
        finally:
            planner.close()
        print('ok')
    '''
    result = _run_python(code, PYROLYZE_RUNTIME_MODE='direct')
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().endswith('ok')


def test_main_smoke_launch_quits_by_itself():
    result = _run_python('''
        from grip_appkit_observatory_demo.main import main
        raise SystemExit(main(['--smoke-seconds', '0.5']))
    ''')
    assert result.returncode == 0, result.stderr


ZONES = ('Australia/Sydney', 'America/Los_Angeles', 'Europe/London', 'UTC', 'Asia/Kolkata')


@pytest.mark.parametrize('site_name', ('Siding Spring', 'Atacama', 'Mauna Kea', 'La Palma', 'Greenwich'))
def test_dark_window_is_one_contiguous_night_at_every_site(site_name):
    """Each site's dark window is a single night ending before dawn, whatever the
    computer's zone; the old machine-local anchor merged two half nights into
    '12:00 -> 12:00 (24.0 h)' for sites whose night crossed the computer's noon."""
    code = f'''
        from datetime import datetime, timedelta
        from grip_appkit_observatory_demo.astro import (
            best_moment, dark_window, find_target, night_anchor, site_named, sun_altitude)
        site = site_named({site_name!r})
        anchor = night_anchor(datetime(2026, 12, 10, 23, 0))
        window = dark_window(anchor, site)
        assert window.start is not None, window
        assert 3.0 < window.hours < 13.0, window
        assert anchor < window.start < window.end < anchor + timedelta(hours=24), window
        moment = window.start
        while moment <= window.end:
            assert sun_altitude(moment, site) < -17.0, moment
            moment += timedelta(minutes=30)
        best, _alt = best_moment(find_target('M42'), window, anchor, site)
        assert window.start <= best <= window.end and sun_altitude(best, site) < -17.0
        print(window.describe(), best.isoformat())
    '''
    outputs = set()
    for zone in ZONES:
        result = _run_python(code, TZ=zone)
        assert result.returncode == 0, (zone, result.stderr)
        outputs.add(result.stdout.strip())
    assert len(outputs) == 1, outputs       # independent of the computer's zone


def test_scene_is_the_same_in_any_computer_time_zone():
    code = f'''
        import sys
        sys.path.insert(0, {str(Path(__file__).parent)!r})
        from test_grip_appkit_observatory_demo import Planner
        planner = Planner()
        try:
            for name in ('night:sun', 'night:moon', 'night:dark', 'plan', 'capture:total'):
                print(planner.text(name))
            print(planner.get('capture:path').URL().path())
            assert planner.errors == []
        finally:
            planner.close()
    '''
    outputs = {}
    for zone in ('America/Los_Angeles', 'UTC', 'Asia/Kolkata'):
        result = _run_python(code, TZ=zone)
        assert result.returncode == 0, (zone, result.stderr)
        outputs[zone] = result.stdout
    assert len(set(outputs.values())) == 1, outputs
    text = next(iter(outputs.values()))
    assert 'at 23:00 AEDT' in text and '/Astro/2026-12-10' in text
