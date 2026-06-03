# Pokemon Analytics

A full-stack Pokémon analytics platform powered by **PokéAPI**, **DuckDB**, and **Streamlit** — Gens 1–9, all 1,026 base-form Pokémon, with a semantic layer of pre-built views that makes querying feel like a pivot table.

## Pipeline

```
PokéAPI ──► fetch_pokemon_data.py ──► 6 CSVs ──► build_db.py ──► pokemon.duckdb
          (async + local cache)                  (semantic views)       │
                                                                        ├──► streamlit run dashboard/app.py
                                                                        └──► pokemon_analysis.ipynb
```

## What's inside

| Layer | What it does |
|---|---|
| **6 CSVs** | Source of truth — Pokémon stats, abilities, encounter locations, type data |
| **DuckDB semantic layer** | 11 pre-built views (`stat_summary_by_type`, `type_matchup_matrix`, `top_pokemon_by_stat`, …) |
| **6-page Streamlit dashboard** | Stats by Type, Power Creep, Type Effectiveness, Pokémon Explorer, Regions, Legendary |
| **Jupyter notebook** | 11 analyses with saved outputs — quick EDA / ad-hoc queries |

## Setup

```bash
# 1. Create and activate a project-local venv
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 2. Install all dependencies (runtime + dev)
pip install -r requirements-dev.txt
```

## Run

```bash
# (Optional) Re-fetch from PokéAPI — only needed to get fresh data
python fetch_pokemon_data.py

# Build (or rebuild) the DuckDB database from the CSVs
python build_db.py

# Launch the dashboard
streamlit run dashboard/app.py

# Run tests
python -m pytest -q

# Open the analysis notebook
jupyter notebook pokemon_analysis.ipynb
```

> **Note:** The dashboard will auto-build `pokemon.duckdb` on first launch if the file is missing,
> so `build_db.py` is optional if the CSVs are already in place.

## Dashboard pages

| Page | What you see |
|---|---|
| 📊 Stats by Type | Avg stats per primary type + per-stat breakdown + radar comparison |
| 📈 Power Creep | Stat trends across Generations 1–9 |
| ⚔️ Type Effectiveness | Full 18×18 matchup heatmap + single-type lookup |
| 🏆 Pokémon Explorer | Filterable scatter + top-N rankings + sortable table |
| 🗺️ Regions | Unique catchable Pokémon per region + type distribution drill-down |
| 🌟 Legendary | Legendary vs Non-Legendary stat comparison + by-generation breakdown |

## Data

All data is fetched from the free, open [PokéAPI](https://pokeapi.co/) and cached locally in
`.api_cache/` so subsequent runs need no network access. The 6 CSV files are committed to the
repo as the source of truth.

## Deploy to Streamlit Community Cloud

1. Push this repo to GitHub (already done if you're reading this there).
2. Go to [share.streamlit.io](https://share.streamlit.io) → **New app**.
3. Point it at `dashboard/app.py` — Streamlit Cloud will install `requirements.txt` automatically.
4. The app auto-builds the DuckDB file from the committed CSVs on first run.
