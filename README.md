# Car Search

Scrape car listings from CarGurus and Tesla, visualize with Pareto frontier analysis.

## Setup

```bash
uv sync
uv run playwright install chromium firefox
```

## Usage

### Scrape from CarGurus

```bash
# Basic usage - copy URL from CarGurus with your filters applied
uv run python main.py --url "https://www.cargurus.com/Cars/l-Used-Tesla-Model-3-d2475"

# Show browser (for solving CAPTCHA)
uv run python main.py --url "..." --visible

# Limit pages
uv run python main.py --url "..." --max-pages 3

# Custom database
uv run python main.py --url "..." --db my_cars.db
```

### Scrape from Tesla

```bash
# Basic usage - scrape Tesla Model 3 used inventory
uv run python -m cargurus_scraper.tesla_scraper --zip 95051

# Tesla has strong bot detection - use visible mode
uv run python -m cargurus_scraper.tesla_scraper --zip 95051 --visible

# Specify model and search range
uv run python -m cargurus_scraper.tesla_scraper --model m3 --zip 95051 --range 100
```

**Note**: Tesla uses aggressive bot detection (Akamai). Headless mode will likely be blocked. Use `--visible` to run with a visible browser window.

### Plot listings

```bash
# Interactive plot
uv run python -m cargurus_scraper.plotter

# Save to file
uv run python -m cargurus_scraper.plotter --output plot.png

# Custom warranty limits
uv run python -m cargurus_scraper.plotter --warranty-year 2019 --warranty-miles 100000
```

## Features

- **Scraper**: Playwright-based scraper that handles JavaScript rendering and pagination
- **Database**: SQLite storage with history tracking (multiple scrapes per listing)
- **Plotter**: Two side-by-side scatter plots with:
  - Price vs Year
  - Price vs Mileage
  - Pareto frontier highlighting (optimal price/year/mileage combinations)
  - Trend lines per trim type (Long Range, Performance, Standard/RWD)
  - Warranty limit lines

## CLI Options

### Scraper (`main.py`)

| Option | Default | Description |
|--------|---------|-------------|
| `--url, -u` | required | CarGurus search URL |
| `--db, -d` | `cars.db` | SQLite database file |
| `--max-pages, -m` | all | Max pages to scrape |
| `--delay` | 3.0 | Seconds between pages |
| `--visible, -v` | false | Show browser window |
| `--quiet, -q` | false | Suppress output |

### Plotter (`-m cargurus_scraper.plotter`)

| Option | Default | Description |
|--------|---------|-------------|
| `--db, -d` | `cars.db` | SQLite database file |
| `--output, -o` | interactive | Output image file |
| `--warranty-year` | 2019 | Warranty year limit (for 2yr ownership) |
| `--warranty-miles` | 100000 | Warranty mileage limit |
# car_research
