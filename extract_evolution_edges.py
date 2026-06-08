#!/usr/bin/env python3
"""
extract_evolution_edges.py
Reads from .api_cache/evolution-chain__*.json (no network calls) and writes
evolution_chains.csv — one row per directed parent→child edge in the evolution
graph, with the trigger conditions flattened out.

A Pokémon with multiple evolutions (Eevee → 8, Tyrogue → 3) produces one row per
branch. Pokémon that don't evolve produce zero rows (rendered as "Does not evolve"
downstream). PokéAPI evolution chains are species-based and already exclude
Mega/Gigantamax forms, so the only guard needed is a max-species-id filter, which
also drops the >10000 regional-variant species ids and any future DLC.

Run: python3 extract_evolution_edges.py
"""

import json
from pathlib import Path

import pandas as pd
from tqdm import tqdm

DATA_DIR  = Path(__file__).parent
CACHE_DIR = DATA_DIR / ".api_cache"
OUT_CSV   = DATA_DIR / "evolution_chains.csv"

# National-dex ceiling — base species ids run 1..1025. Regional-variant species
# (Galarian/Hisuian/etc.) live above 10000 in PokéAPI and are excluded here so the
# kids Pokédex, which keys everything on Number ≤ 1025, can always resolve members.
MAX_SPECIES_ID = 1025

COLS = [
    "species_id", "evolves_into_id", "trigger", "min_level", "min_happiness",
    "trigger_item", "time_of_day", "location", "held_item", "known_move", "chain_id",
]


def _species_id(node: dict) -> int | None:
    """Parse the trailing integer id out of a chain node's species URL."""
    url = (node.get("species") or {}).get("url", "")
    tail = url.rstrip("/").split("/")[-1]
    return int(tail) if tail.isdigit() else None


def _name(obj) -> str:
    """Return the .name of a nested {name, url} object, or '' if absent."""
    return (obj or {}).get("name", "") or ""


def _walk(node: dict, chain_id: int, rows: list[dict]) -> None:
    """Depth-first walk: emit one edge per (node → each child), then recurse."""
    parent_id = _species_id(node)
    for child in node.get("evolves_to", []):
        child_id = _species_id(child)
        details = child.get("evolution_details") or []

        # Guards (skip the edge but keep walking the subtree):
        #  1. out-of-range species ids (regional variants ≥ 10000, future DLC);
        #  2. empty evolution_details — PokéAPI links some non-evolutions this way
        #     (e.g. Phione "evolves_to" Manaphy is a breeding relationship, NOT an
        #     evolution). A real evolution always carries at least one trigger.
        if (
            parent_id is None or child_id is None
            or parent_id > MAX_SPECIES_ID or child_id > MAX_SPECIES_ID
            or not details
        ):
            _walk(child, chain_id, rows)
            continue

        # evolution_details is usually a single-element list; take the first
        # (the primary, most-canonical trigger for this branch).
        d = details[0]

        rows.append({
            "species_id":      parent_id,
            "evolves_into_id": child_id,
            "trigger":         _name(d.get("trigger")),
            "min_level":       d.get("min_level"),
            "min_happiness":   d.get("min_happiness"),
            "trigger_item":    _name(d.get("item")),
            "time_of_day":     d.get("time_of_day") or "",
            "location":        _name(d.get("location")),
            "held_item":       _name(d.get("held_item")),
            "known_move":      _name(d.get("known_move")),
            "chain_id":        chain_id,
        })

        _walk(child, chain_id, rows)


def process(chain_path: Path) -> list[dict]:
    raw = chain_path.read_text()
    if raw == "null":
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []

    chain_id = data.get("id")
    root = data.get("chain")
    if chain_id is None or not root:
        return []

    rows: list[dict] = []
    _walk(root, chain_id, rows)
    return rows


def main():
    chain_files = sorted(
        CACHE_DIR.glob("evolution-chain__*.json"),
        key=lambda f: int(f.stem.split("__")[1]) if f.stem.split("__")[1].isdigit() else 0,
    )
    if not chain_files:
        print(
            "No evolution-chain__*.json found in .api_cache/. "
            "Run `python3 fetch_pokemon_data.py` first to populate the cache."
        )
        return

    rows: list[dict] = []
    for cf in tqdm(chain_files, desc="Flattening chains", unit="chain"):
        rows.extend(process(cf))

    df = pd.DataFrame(rows)[COLS]
    df = (
        df.sort_values(["chain_id", "species_id", "evolves_into_id"])
        .drop_duplicates()
        .reset_index(drop=True)
    )
    # Nullable integer columns keep blanks (rather than 0/NaN noise) for level/happiness.
    df["min_level"]     = df["min_level"].astype("Int64")
    df["min_happiness"] = df["min_happiness"].astype("Int64")
    df.to_csv(OUT_CSV, index=False)

    print(f"\nWrote {len(df)} edges → {OUT_CSV.name}")
    print(f"  Unique chains: {df['chain_id'].nunique()}")

    # Spot checks called out in the plan.
    eevee = df[df["species_id"] == 133]
    tyrogue = df[df["species_id"] == 236]
    bulba = df[df["chain_id"] == 1]
    print(f"  Eevee (133) branches:   {len(eevee)}  (expect 8)")
    print(f"  Tyrogue (236) branches: {len(tyrogue)}  (expect 3)")
    print(f"  Kangaskhan (115) rows:  {len(df[df['species_id'] == 115])}  (expect 0)")
    print(f"  Max species id present: {max(df['species_id'].max(), df['evolves_into_id'].max())}  (expect ≤ {MAX_SPECIES_ID})")
    print("  Bulbasaur chain edges:")
    for _, r in bulba.iterrows():
        print(f"    {r['species_id']} → {r['evolves_into_id']}  ({r['trigger']}, Lv {r['min_level']})")


if __name__ == "__main__":
    main()
