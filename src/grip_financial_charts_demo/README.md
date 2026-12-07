# Financial charts

Explore daily price and volume history in a native Qt chart built with GRIP
and PyRolyze. Adapted from [Edifice’s financial charts example](https://github.com/pyedifice/pyedifice/blob/master/examples/financial_charts.py).

## Run

From the `grip-py-demo` repository root, run the demo with simulated data.

```bash
uv run --locked --extra financial-charts grip-financial-charts-demo
```

To fetch a year of daily bars from Yahoo Finance, use `--live`.

```bash
uv run --locked --extra financial-charts --extra yahoo-finance grip-financial-charts-demo --live
```

Enter a ticker and press **Load** or **Enter**. Add or remove series, switch
between **Close** and **Volume**, or select **EMA** to smooth a series. Each
row shows its own loading status or bar count.

A shared async tap fetches history by ticker. Function taps derive the
curves and status labels, so either data provider works with the same view.
