# Car Search

Find a good deal on a used Tesla. This tool collects listings from CarGurus (and, when it
lets you, from Tesla's own used inventory), then shows which cars no other listing beats on
price, age and mileage together.

![Example plot](examples/pareto_plot.png)

## Install

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), which also installs
Python for you. Then:

```bash
git clone https://github.com/robin271828/car_research.git
cd car_research
uv sync
uv run playwright install chromium
```

On Linux, if the browser does not start, run `uv run playwright install-deps chromium` too.

## Use

Collect Model 3 listings within 100 miles of your ZIP code, then plot them:

```bash
uv run car-search cargurus --model 3 --zip 95051 --range 100
uv run car-search plot
```

`plot` prints the best cars with links and opens the chart. Add `--output plot.png` to save
it to a file instead.

Listings are saved in `cars.db`. Running a search again adds new cars and updates prices,
but sold cars stay in the file. Use a separate file for each model, and a new one when you
want a fresh start:

```bash
uv run car-search cargurus --model y --zip 95051 --db model-y.db
uv run car-search plot --db model-y.db
```

Only cars inside the radius are collected, not ones a dealer would deliver from further away.

To use more filters (price, trim, year) or include delivery, set them on https://www.cargurus.com and pass the
address of the results page, in quotes:

```bash
uv run car-search cargurus --url "https://www.cargurus.com/search?..."
```

To try the plot without collecting anything:

```bash
uv run car-search plot --db examples/cargurus-model3-2025-11.db
```

### Tesla's own inventory

```bash
uv run car-search tesla --model 3 --zip 95051
```

This opens a browser window. Tesla has strong bot detection and may refuse with "Tesla
blocked the request". In that case use `cargurus`.

## Options

`uv run car-search <command> --help` lists everything. The most useful ones:

| Command | Option | Default | Meaning |
|---|---|---|---|
| `cargurus`, `tesla` | `--model` | `3` | `3`, `y`, `s` or `x` |
| `cargurus`, `tesla` | `--zip` | | ZIP code to search around |
| `cargurus`, `tesla` | `--range` | `100` | Search radius in miles, `0` for nationwide |
| `cargurus` | `--max-pages` | all | Stop after this many pages |
| `cargurus` | `--visible` | off | Show the browser, to solve a CAPTCHA |
| `plot` | `--output` | | Save the chart to an image |
| `plot` | `--warranty-year` | this year - 6 | Oldest model year to consider |
| `plot` | `--warranty-miles` | `100000` | Battery warranty mileage limit |
| `plot` | `--color-by` | `trim` | `trim` or `source` |

The warranty defaults assume an 8 year, 100,000 mile battery warranty that should last
through two years of ownership. Some trims are covered for more miles, so check the car you
are buying.

## Development

```bash
uv run pytest
```

The sites change their pages now and then. If `cargurus` reports that the format may have
changed, `cargurus_scraper/parser.py` is the place to look.
