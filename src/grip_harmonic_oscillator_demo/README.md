# Harmonic oscillator

Animate a damped oscillator in a native Qt chart built with GRIP and
PyRolyze. Adapted from [Edifice’s harmonic oscillator example](https://github.com/pyedifice/pyedifice/blob/master/examples/harmonic_oscillator.py).

## Run

From the `grip-py-demo` repository root, run the demo.

```bash
uv run --locked --extra harmonic-oscillator grip-harmonic-oscillator-demo
```

Use **Play** and **Pause** to control the orange displacement marker.
**Reset** returns it to time zero. Adjusting the angular frequency or
damping redraws the curve and resets the elapsed time.

A GRIP async stream supplies ticks during playback. Separate function taps
derive the current marker position and the ten-second displacement curve.
