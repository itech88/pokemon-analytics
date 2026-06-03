import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

import streamlit as st

st.set_page_config(
    page_title="Pokemon Dashboard",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

from db import get_con

con = get_con()

st.title("⚡ Pokemon Dashboard")
st.markdown("Powered by **DuckDB** + **Streamlit** — data from PokéAPI (Gens 1–9)")

# ── KPI row ──────────────────────────────────────────────────────────────────
c1, c2, c3, c4, c5 = st.columns(5)

total, base, leg, with_loc, gens = con.sql("""
    SELECT
        (SELECT COUNT(*) FROM raw_pokemon),
        (SELECT COUNT(*) FROM pokemon_base),
        (SELECT COUNT(*) FROM pokemon_base WHERE Legendary),
        (SELECT COUNT(DISTINCT Number) FROM raw_locations),
        (SELECT COUNT(DISTINCT Generation) FROM pokemon_base)
""").fetchone()

c1.metric("Total Entries (incl. forms)", f"{total:,}")
c2.metric("Base-Form Pokemon", f"{base:,}")
c3.metric("Legendaries & Mythicals", f"{leg:,}")
c4.metric("Pokemon w/ Location Data", f"{with_loc:,}")
c5.metric("Generations", f"{gens}")

st.divider()
st.markdown("""
### Navigation
Use the **sidebar** to switch between report pages:

| Page | What it shows |
|---|---|
| 📊 Stats by Type | Avg stats per primary type + radar comparison |
| 📈 Power Creep | Stat trends across generations |
| ⚔️ Type Effectiveness | Full 18×18 matchup heatmap |
| 🏆 Pokemon Explorer | Filterable table + top rankings |
| 🗺️ Regions | Where to find Pokemon by region |
| 🌟 Legendary | Legendary vs non-legendary breakdown |
""")
