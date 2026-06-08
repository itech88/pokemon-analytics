#!/usr/bin/env python3
"""
fetch_pokemon_data.py
Populate all 5 Pokemon CSVs from PokeAPI (https://pokeapi.co/).

Outputs:
  pokemon_data.csv        — all Pokemon + forms with base stats
  Pokemon_Abilities.csv   — every ability per Pokemon
  Pokemon_Locations.csv   — wild encounter areas with region + rate
  Types_Attributes.csv    — type summary (semicolon-separated relations)
  Type_weakness.csv       — same as Types_Attributes (kept for compatibility)
  Type_effectiveness.csv  — normalized (AttackingType, DefendingType, Multiplier)

Caches raw API responses in .api_cache/ so re-runs are instant.
"""

import asyncio
import json
import logging
from pathlib import Path

import aiohttp
import pandas as pd
from tqdm import tqdm

# ── Config ───────────────────────────────────────────────────────────────────

BASE_URL   = "https://pokeapi.co/api/v2"
DATA_DIR   = Path(__file__).parent
CACHE_DIR  = DATA_DIR / ".api_cache"
CONCURRENT = 30  # simultaneous HTTP requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

GENERATION_MAP = {
    "generation-i":   1, "generation-ii":  2, "generation-iii": 3,
    "generation-iv":  4, "generation-v":   5, "generation-vi":  6,
    "generation-vii": 7, "generation-viii":8, "generation-ix":  9,
}

STAT_MAP = {
    "hp": "HP", "attack": "Attack", "defense": "Defense",
    "special-attack": "SpAtk", "special-defense": "SpDef", "speed": "Speed",
}

ALL_TYPES = [
    "normal", "fire", "water", "electric", "grass", "ice",
    "fighting", "poison", "ground", "flying", "psychic", "bug",
    "rock", "ghost", "dragon", "dark", "steel", "fairy",
]

# Encounter methods that represent genuine wild Pokémon catchable through normal gameplay.
# Excludes: gift, gift-egg, island-scan, overworld-flying-special, overworld-special,
# snag/snag-rematch (Colosseum), npc-trade, and item-triggered scripted encounters
# (pokeflute, devon-scope, squirt-bottle, wailmer-pail).
# JSON path: version_details[n].encounter_details[n].method.name
WILD_METHODS = {
    # Standard grass / overworld
    "walk", "grass", "overworld", "dark-grass",
    # Gen 5 & 6 shaking / rippling spots
    "grass-spots", "cave-spots", "surf-spots",
    "super-rod-spots", "bubbling-spots", "bridge-spots",
    "sos-from-bubbling-spot",
    # Water / fishing
    "surf", "old-rod", "good-rod", "super-rod",
    "overworld-water", "feebas-tile-fishing", "seaweed",
    # Let's Go flying overworld (catchable birds/Pokémon in sky — NOT overworld-flying-special)
    "overworld-flying",
    # Cave & rock
    "cave", "rock-smash",
    "headbutt", "headbutt-dark", "headbutt-normal",
    "headbutt-high", "headbutt-low",
    # Gen 5
    "horde", "hidden-grotto",
    # Gen 4
    "honey-tree", "pokeradar", "pokeradar-chain",
    # Gen 6 biomes
    "yellow-flowers", "red-flowers", "purple-flowers", "rough-terrain",
    "roaming-grass", "roaming-water",
    # Gen 7
    "sos-encounter",
    # Gen 8
    "run-ahead", "berry-piles", "shaking-trees", "slots",
    "electric-terrain", "grass-terrain", "misty-terrain", "rocky-terrain",
    # Misc single-appearance wild (legendary spots, etc.)
    "only-one",
}

# Names where the hyphen is part of the base name, not a form separator
HYPHENATED_BASE_NAMES = {
    "nidoran-f", "nidoran-m", "ho-oh", "porygon-z", "type-null",
    "mr-mime", "mr-mime-galar", "mr-rime", "mime-jr", "hakamo-o",
    "jangmo-o", "kommo-o", "tapu-koko", "tapu-lele", "tapu-bulu",
    "tapu-fini", "great-tusk", "scream-tail", "brute-bonnet",
    "flutter-mane", "slither-wing", "sandy-shocks", "iron-treads",
    "iron-bundle", "iron-hands", "iron-jugulis", "iron-moth",
    "iron-thorns", "roaring-moon", "iron-valiant", "walking-wake",
    "iron-leaves", "gouging-fire", "raging-bolt", "iron-boulder",
    "iron-crown", "chi-yu", "chien-pao", "ting-lu", "wo-chien",
}

SPECIAL_DISPLAY = {
    "nidoran-f":    "Nidoran♀",
    "nidoran-m":    "Nidoran♂",
    "ho-oh":        "Ho-Oh",
    "porygon-z":    "Porygon-Z",
    "type-null":    "Type: Null",
    "mr-mime":      "Mr. Mime",
    "mr-rime":      "Mr. Rime",
    "mime-jr":      "Mime Jr.",
}

# ── Caching fetch ─────────────────────────────────────────────────────────────

def _cache_path(url: str) -> Path:
    key = url.replace(BASE_URL, "").strip("/").replace("/", "__")
    # keep query strings readable
    key = key.replace("?", "__").replace("&", "_").replace("=", "-")
    return CACHE_DIR / f"{key}.json"


async def fetch(
    session: aiohttp.ClientSession,
    url: str,
    sem: asyncio.Semaphore,
    retries: int = 4,
) -> dict | list | None:
    cp = _cache_path(url)
    if cp.exists():
        raw = cp.read_text()
        return json.loads(raw)  # returns None if cached as "null"

    for attempt in range(retries):
        try:
            async with sem:
                async with session.get(
                    url, timeout=aiohttp.ClientTimeout(total=30)
                ) as resp:
                    if resp.status == 404:
                        cp.write_text("null")
                        return None
                    resp.raise_for_status()
                    data = await resp.json(content_type=None)
            cp.write_text(json.dumps(data))
            return data
        except Exception as exc:
            if attempt == retries - 1:
                log.warning("Failed %s — %s", url, exc)
                return None
            await asyncio.sleep(2 ** attempt)
    return None


# ── Module-level caches (populated during async run) ─────────────────────────

_species_cache:  dict[int, dict | None]          = {}
_area_cache:     dict[str, tuple[str, str]]      = {}   # url → (region, eng_name)


async def _get_species(session, sem, url: str) -> dict | None:
    sid = int(url.rstrip("/").split("/")[-1])
    if sid not in _species_cache:
        _species_cache[sid] = await fetch(session, url, sem)
    return _species_cache[sid]


async def _get_area_info(session, sem, area_url: str) -> tuple[str, str]:
    """Return (region_name, english_area_name) for a location-area URL."""
    if area_url in _area_cache:
        return _area_cache[area_url]

    area = await fetch(session, area_url, sem)
    if not area:
        fallback = area_url.rstrip("/").split("/")[-1].replace("-", " ").title()
        _area_cache[area_url] = ("Unknown", fallback)
        return _area_cache[area_url]

    # English area name — prefer localized names array, fall back to the API slug
    eng_name = next(
        (n["name"] for n in area.get("names", []) if n["language"]["name"] == "en"),
        area.get("name", area_url.rstrip("/").split("/")[-1]).replace("-", " ").title(),
    )

    # Region via parent location
    region = "Unknown"
    loc_url = area.get("location", {}).get("url")
    if loc_url:
        loc = await fetch(session, loc_url, sem)
        if loc and loc.get("region"):
            region = loc["region"]["name"].title()

    _area_cache[area_url] = (region, eng_name)
    return _area_cache[area_url]


# ── Name formatting ───────────────────────────────────────────────────────────

def _english_species_name(species: dict) -> str:
    return next(
        (n["name"] for n in species.get("names", []) if n["language"]["name"] == "en"),
        species.get("name", "Unknown").title(),
    )


def _display_name(api_name: str, species_eng: str, is_default: bool) -> str:
    if is_default:
        return species_eng

    # Check special display overrides
    if api_name in SPECIAL_DISPLAY:
        return SPECIAL_DISPLAY[api_name]

    # Find where the species slug ends in the api_name
    slug = (
        species_eng.lower()
        .replace(" ", "-")
        .replace(".", "")
        .replace("'", "")
        .replace("♀", "f")
        .replace("♂", "m")
        .replace("é", "e")
        .replace(":", "")
    )

    if api_name.startswith(slug + "-"):
        variant_raw = api_name[len(slug) + 1:]
        variant = " ".join(p.title() for p in variant_raw.split("-"))
        return f"{species_eng} ({variant})"

    # Fallback: check HYPHENATED_BASE_NAMES for compound names
    for base in sorted(HYPHENATED_BASE_NAMES, key=len, reverse=True):
        if api_name == base:
            return SPECIAL_DISPLAY.get(base, base.replace("-", " ").title())
        if api_name.startswith(base + "-"):
            base_display = SPECIAL_DISPLAY.get(base, base.replace("-", " ").title())
            variant_raw = api_name[len(base) + 1:]
            variant = " ".join(p.title() for p in variant_raw.split("-"))
            return f"{base_display} ({variant})"

    # Last resort
    return api_name.replace("-", " ").title()


# ── Process one Pokemon entry ─────────────────────────────────────────────────

async def _process_one(
    session: aiohttp.ClientSession,
    sem: asyncio.Semaphore,
    entry: dict,
) -> dict:
    """Fetch a single pokemon entry and return bundled rows."""
    poke = await fetch(session, entry["url"], sem)
    if not poke:
        return {}

    species_url = poke["species"]["url"]
    species_id  = int(species_url.rstrip("/").split("/")[-1])
    species     = await _get_species(session, sem, species_url)
    if not species:
        return {}

    # ── Stats ────────────────────────────────────────────────────────
    stats = {
        STAT_MAP[s["stat"]["name"]]: s["base_stat"]
        for s in poke["stats"]
        if s["stat"]["name"] in STAT_MAP
    }

    # ── Types ────────────────────────────────────────────────────────
    sorted_types = sorted(poke["types"], key=lambda t: t["slot"])
    type1 = sorted_types[0]["type"]["name"].title() if sorted_types else ""
    type2 = sorted_types[1]["type"]["name"].title() if len(sorted_types) > 1 else ""

    # ── Generation + Legendary ───────────────────────────────────────
    gen_name   = species.get("generation", {}).get("name", "generation-i")
    generation = GENERATION_MAP.get(gen_name, 1)
    legendary  = species.get("is_legendary", False) or species.get("is_mythical", False)

    # ── Display name ─────────────────────────────────────────────────
    species_eng = _english_species_name(species)
    is_default  = poke.get("is_default", True)
    display     = _display_name(poke["name"], species_eng, is_default)

    # ── Abilities ────────────────────────────────────────────────────
    abilities = [
        {
            "Number":      species_id,
            "AbilityName": a["ability"]["name"].replace("-", " ").title(),
            "IsHidden":    a["is_hidden"],
        }
        for a in poke.get("abilities", [])
    ]

    # ── Wild encounters ───────────────────────────────────────────────
    enc_url  = poke.get("location_area_encounters")
    enc_raw  = (await fetch(session, enc_url, sem)) if enc_url else []
    enc_raw  = enc_raw or []

    # Keep only entries where at least one encounter detail uses a genuine wild method.
    # This removes gift, island-scan, overworld-flying-special, and other non-wild types
    # that PokéAPI includes but that don't represent freely catchable wild Pokémon.
    enc_raw = [
        enc for enc in enc_raw
        if any(
            ed.get("method", {}).get("name") in WILD_METHODS
            for vd in enc.get("version_details", [])
            for ed in vd.get("encounter_details", [])
        )
    ]

    encounters = []
    for enc in enc_raw:
        area_url = enc["location_area"]["url"]
        region, area_name = await _get_area_info(session, sem, area_url)
        # max_chance sums encounter slots across all methods per version and can
        # exceed 100 — cap to keep EncounterRate a true percentage value.
        max_rate = min(
            max((vd["max_chance"] for vd in enc.get("version_details", [])), default=0),
            100,
        )
        encounters.append({
            "Number":       species_id,
            "Region":       region,
            "AreaName":     area_name,
            "EncounterRate": max_rate,
        })

    return {
        "pokemon": {
            "Number":     species_id,
            "Name":       display,
            "Type1":      type1,
            "Type2":      type2,
            **stats,
            "Generation": generation,
            "Legendary":  str(legendary).upper(),
        },
        "abilities":  abilities,
        "encounters": encounters,
    }


# ── Type effectiveness ────────────────────────────────────────────────────────

async def _fetch_types(session: aiohttp.ClientSession, sem: asyncio.Semaphore):
    summary_rows = []
    effectiveness_rows = []

    for type_name in ALL_TYPES:
        data = await fetch(session, f"{BASE_URL}/type/{type_name}", sem)
        if not data:
            continue

        dr = data["damage_relations"]
        tn = type_name.title()

        strong  = [t["name"].title() for t in dr["double_damage_to"]]
        weak    = [t["name"].title() for t in dr["double_damage_from"]]
        resist  = [t["name"].title() for t in dr["half_damage_from"]]
        immune  = [t["name"].title() for t in dr["no_damage_from"]]

        summary_rows.append({
            "TypeName":     tn,
            "StrongAgainst": ";".join(strong),
            "WeakAgainst":   ";".join(weak),
            "ResistantTo":   ";".join(resist),
            "ImmuneFrom":    ";".join(immune),
        })

        for t in dr["double_damage_to"]:
            effectiveness_rows.append({"AttackingType": tn, "DefendingType": t["name"].title(), "Multiplier": 2.0})
        for t in dr["half_damage_to"]:
            effectiveness_rows.append({"AttackingType": tn, "DefendingType": t["name"].title(), "Multiplier": 0.5})
        for t in dr["no_damage_to"]:
            effectiveness_rows.append({"AttackingType": tn, "DefendingType": t["name"].title(), "Multiplier": 0.0})

    return summary_rows, effectiveness_rows


# ── Evolution chains ──────────────────────────────────────────────────────────

async def fetch_evolution_chains(
    session: aiohttp.ClientSession, sem: asyncio.Semaphore
) -> int:
    """Fetch every unique evolution-chain endpoint referenced by the cached
    species files. The chain URLs are already present in pokemon-species__*.json
    (field: evolution_chain.url), so no discovery fetch is needed — we just read
    the cache, collect the unique set, and fetch each chain (cached on disk so
    re-runs are instant). Returns the number of chains fetched."""
    chain_urls: set[str] = set()
    for sp_path in CACHE_DIR.glob("pokemon-species__*.json"):
        raw = sp_path.read_text()
        if raw == "null":
            continue
        try:
            species = json.loads(raw)
        except json.JSONDecodeError:
            continue
        url = (species.get("evolution_chain") or {}).get("url")
        if url:
            chain_urls.add(url)

    log.info("Found %d unique evolution chains to fetch…", len(chain_urls))
    tasks = [fetch(session, url, sem) for url in chain_urls]
    fetched = 0
    for coro in tqdm(
        asyncio.as_completed(tasks),
        total=len(tasks),
        desc="Evo chains",
        unit="chain",
    ):
        if await coro:
            fetched += 1
    return fetched


# ── Main ──────────────────────────────────────────────────────────────────────

async def main():
    CACHE_DIR.mkdir(exist_ok=True)
    sem = asyncio.Semaphore(CONCURRENT)

    async with aiohttp.ClientSession() as session:

        # 1. Full pokemon listing
        log.info("Fetching master pokemon list…")
        listing = await fetch(session, f"{BASE_URL}/pokemon?limit=10000", sem)
        all_entries = listing["results"]
        log.info("Found %d total pokemon entries (base forms + variants)", len(all_entries))

        # 2. Process all pokemon concurrently
        log.info("Fetching pokemon details — this takes a few minutes on first run…")
        tasks = [_process_one(session, sem, e) for e in all_entries]

        pokemon_rows:   list[dict] = []
        ability_rows:   list[dict] = []
        encounter_rows: list[dict] = []

        for coro in tqdm(
            asyncio.as_completed(tasks),
            total=len(tasks),
            desc="Pokemon",
            unit="mon",
        ):
            result = await coro
            if result:
                if result.get("pokemon"):
                    pokemon_rows.append(result["pokemon"])
                ability_rows.extend(result.get("abilities", []))
                encounter_rows.extend(result.get("encounters", []))

        # 3. Type data
        log.info("Fetching type effectiveness…")
        type_summary, type_effectiveness = await _fetch_types(session, sem)

        # 4. Evolution chains — cached to .api_cache/evolution-chain__*.json.
        # The flattening into evolution_chains.csv is done by the separate
        # zero-network script extract_evolution_edges.py.
        log.info("Fetching evolution chains…")
        n_chains = await fetch_evolution_chains(session, sem)
        log.info("Evolution chains cached    → %d chains", n_chains)

    # 5. Write CSVs
    log.info("Writing CSVs…")

    POKEMON_COLS = [
        "Number", "Name", "Type1", "Type2",
        "HP", "Attack", "Defense", "SpAtk", "SpDef", "Speed",
        "Generation", "Legendary",
    ]
    df_pokemon = (
        pd.DataFrame(pokemon_rows)
        .sort_values(["Number", "Name"])
        .reset_index(drop=True)
    )
    df_pokemon[POKEMON_COLS].to_csv(DATA_DIR / "pokemon_data.csv", index=False)
    log.info("pokemon_data.csv           → %d rows", len(df_pokemon))

    # Deduplicate exact rows only — same (Number, AbilityName, IsHidden).
    # Keep (Number, AbilityName, False) and (Number, AbilityName, True) as separate rows
    # when an ability is a regular ability on one form and a hidden ability on another
    # (e.g. Hustle is regular on Alolan Rattata, hidden on base Rattata).
    df_abilities = (
        pd.DataFrame(ability_rows)
        .sort_values(["Number", "AbilityName", "IsHidden"])
        .drop_duplicates()
        .reset_index(drop=True)
    )
    df_abilities.to_csv(DATA_DIR / "Pokemon_Abilities.csv", index=False)
    log.info("Pokemon_Abilities.csv      → %d rows", len(df_abilities))

    df_enc = (
        pd.DataFrame(encounter_rows)
        .drop_duplicates(subset=["Number", "Region", "AreaName"])
        .sort_values(["Number", "Region", "AreaName"])
        .reset_index(drop=True)
    )
    df_enc.to_csv(DATA_DIR / "Pokemon_Locations.csv", index=False)
    log.info("Pokemon_Locations.csv      → %d rows", len(df_enc))

    df_types = pd.DataFrame(type_summary)
    df_types.to_csv(DATA_DIR / "Types_Attributes.csv", index=False)
    df_types.to_csv(DATA_DIR / "Type_weakness.csv",    index=False)
    log.info("Types_Attributes.csv       → %d rows", len(df_types))
    log.info("Type_weakness.csv          → %d rows (same data)", len(df_types))

    df_eff = pd.DataFrame(type_effectiveness)
    df_eff.to_csv(DATA_DIR / "Type_effectiveness.csv", index=False)
    log.info("Type_effectiveness.csv     → %d rows (normalized bonus file)", len(df_eff))

    log.info("All done!")


if __name__ == "__main__":
    asyncio.run(main())
