#!/usr/bin/env python3
"""
extract_pokedex_data.py
Reads from .api_cache/ (no network calls) and writes pokedex_data.csv with
rich metadata for all 1,025 base-form Pokémon: sprites, flavor text, physical
stats, capture rate, egg groups, etc.

Run: python3 extract_pokedex_data.py
"""

import json
import re
import sys
from pathlib import Path

import pandas as pd
from tqdm import tqdm

DATA_DIR  = Path(__file__).parent
CACHE_DIR = DATA_DIR / ".api_cache"
OUT_CSV   = DATA_DIR / "pokedex_data.csv"

CDN = "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon"

COLS = [
    "Number", "HeightM", "WeightKg", "BaseExperience",
    "ArtworkURL", "AnimatedGifURL",
    "CaptureRate", "BaseHappiness", "GenderRate",
    "Genus", "FlavorText", "Color", "Shape", "Habitat",
    "EggGroup1", "EggGroup2", "GrowthRate",
]


def _clean_text(raw: str) -> str:
    """Strip form-feeds, newlines, and extra whitespace from Pokédex text."""
    return re.sub(r"\s+", " ", raw.replace("\f", " ").replace("\n", " ")).strip()


def _latest_en_flavor(species: dict) -> str:
    entries = [
        e["flavor_text"]
        for e in reversed(species.get("flavor_text_entries", []))
        if e["language"]["name"] == "en"
    ]
    return _clean_text(entries[0]) if entries else ""


def _en_genus(species: dict) -> str:
    for g in species.get("genera", []):
        if g["language"]["name"] == "en":
            return g["genus"]
    return ""


def process(species_id: int) -> dict | None:
    sp_path = CACHE_DIR / f"pokemon-species__{species_id}.json"
    pk_path = CACHE_DIR / f"pokemon__{species_id}.json"

    if not sp_path.exists() or not pk_path.exists():
        return None

    sp_raw = sp_path.read_text()
    pk_raw = pk_path.read_text()
    if sp_raw == "null" or pk_raw == "null":
        return None

    species = json.loads(sp_raw)
    pokemon = json.loads(pk_raw)

    # Skip non-default forms (alternate IDs stored separately)
    if not pokemon.get("is_default", True):
        return None

    egg_groups = [e["name"].replace("-", " ").title()
                  for e in species.get("egg_groups", [])]

    habitat = (species.get("habitat") or {}).get("name", "")
    habitat = habitat.replace("-", " ").title() if habitat else "Unknown"

    animated_gif = (
        pokemon.get("sprites", {})
        .get("other", {})
        .get("showdown", {})
        .get("front_default") or f"{CDN}/other/showdown/{species_id}.gif"
    )

    return {
        "Number":         species_id,
        "HeightM":        round(pokemon.get("height", 0) / 10.0, 1),
        "WeightKg":       round(pokemon.get("weight", 0) / 10.0, 1),
        "BaseExperience": pokemon.get("base_experience") or 0,
        "ArtworkURL":     f"{CDN}/other/official-artwork/{species_id}.png",
        "AnimatedGifURL": animated_gif,
        "CaptureRate":    species.get("capture_rate", 0),
        "BaseHappiness":  species.get("base_happiness", 0),
        "GenderRate":     species.get("gender_rate", -1),
        "Genus":          _en_genus(species),
        "FlavorText":     _latest_en_flavor(species),
        "Color":          (species.get("color") or {}).get("name", "").title(),
        "Shape":          (species.get("shape") or {}).get("name", "").replace("-", " ").title(),
        "Habitat":        habitat,
        "EggGroup1":      egg_groups[0] if len(egg_groups) > 0 else "",
        "EggGroup2":      egg_groups[1] if len(egg_groups) > 1 else "",
        "GrowthRate":     (species.get("growth_rate") or {}).get("name", "").replace("-", " ").title(),
    }


def main():
    # Discover all species IDs from cache
    species_ids = sorted(
        int(f.stem.split("__")[1])
        for f in CACHE_DIR.glob("pokemon-species__*.json")
        if f.stem.split("__")[1].isdigit()
    )

    rows = []
    for sid in tqdm(species_ids, desc="Extracting", unit="mon"):
        row = process(sid)
        if row:
            rows.append(row)

    df = pd.DataFrame(rows)[COLS]
    df.to_csv(OUT_CSV, index=False)
    print(f"\nWrote {len(df)} rows → {OUT_CSV.name}")

    # Quick sanity check
    missing_artwork = df["ArtworkURL"].isna().sum()
    missing_flavor  = (df["FlavorText"] == "").sum()
    print(f"  Missing ArtworkURL:  {missing_artwork}")
    print(f"  Missing FlavorText:  {missing_flavor}")
    print(f"  Sample (#6 Charizard):")
    row6 = df[df["Number"] == 6].iloc[0]
    for col in COLS:
        val = str(row6[col])
        print(f"    {col:18} {val[:80]}")


if __name__ == "__main__":
    main()
