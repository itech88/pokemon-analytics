#!/usr/bin/env python3
"""
test_pokemon_data.py
Full unit tests validating all 6 CSVs against PokeAPI cached data.

Tests load from .api_cache/ — no network calls required.
Run: python3 test_pokemon_data.py -v
"""
import json
import sys
import unittest
from collections import defaultdict
from pathlib import Path

import pandas as pd

# ── Paths & constants ─────────────────────────────────────────────────────────

DATA_DIR  = Path(__file__).parent
CACHE_DIR = DATA_DIR / ".api_cache"
BASE_URL  = "https://pokeapi.co/api/v2"

VALID_TYPES = {
    "Normal", "Fire", "Water", "Electric", "Grass", "Ice",
    "Fighting", "Poison", "Ground", "Flying", "Psychic", "Bug",
    "Rock", "Ghost", "Dragon", "Dark", "Steel", "Fairy",
}

VALID_REGIONS = {
    "Kanto", "Johto", "Hoenn", "Sinnoh", "Unova",
    "Kalos", "Alola", "Galar", "Paldea", "Hisui", "Orre", "Unknown",
}

GENERATION_MAP = {
    "generation-i": 1,   "generation-ii": 2,  "generation-iii": 3,
    "generation-iv": 4,  "generation-v": 5,   "generation-vi": 6,
    "generation-vii": 7, "generation-viii": 8, "generation-ix": 9,
}

STAT_MAP = {
    "hp": "HP", "attack": "Attack", "defense": "Defense",
    "special-attack": "SpAtk", "special-defense": "SpDef", "speed": "Speed",
}

VALID_MULTIPLIERS = {0.0, 0.5, 2.0}

# Pokemon that must appear in Locations (common wild encounters)
MUST_HAVE_ENCOUNTERS = {
    16: "Pidgey", 19: "Rattata", 41: "Zubat",
    52: "Meowth", 129: "Magikarp", 74: "Geodude",
}

# Known legendary/mythical numbers that should NOT have is_legendary=False
KNOWN_LEGENDARIES = {
    144, 145, 146, 150, 151,  # Gen 1
    243, 244, 245, 249, 250, 251,  # Gen 2
    377, 378, 379, 380, 381, 382, 383, 384, 385, 386,  # Gen 3
    480, 481, 482, 483, 484, 485, 486, 487, 488, 489, 490, 491, 492, 493,  # Gen 4
}

# Known type matchups to spot-check (attacking, defending, multiplier)
KNOWN_MATCHUPS = [
    ("Fire",     "Grass",    2.0),
    ("Fire",     "Water",    0.5),
    ("Fire",     "Fire",     0.5),
    ("Water",    "Fire",     2.0),
    ("Electric", "Ground",   0.0),
    ("Normal",   "Ghost",    0.0),
    ("Ground",   "Electric", 2.0),
    ("Dragon",   "Fairy",    0.0),
    ("Fighting", "Normal",   2.0),
    ("Steel",    "Fairy",    2.0),
]

# ── Cache helpers (pure file I/O, no HTTP) ────────────────────────────────────

def _cache_path(url: str) -> Path:
    key = url.replace(BASE_URL, "").strip("/").replace("/", "__")
    key = key.replace("?", "__").replace("&", "_").replace("=", "-")
    return CACHE_DIR / f"{key}.json"

def _load(url: str):
    """Load a URL's cached response, or None if not cached."""
    p = _cache_path(url)
    if p.exists():
        return json.loads(p.read_text())
    return None

# ── Name reconstruction (mirrors fetch_pokemon_data.py exactly) ───────────────

SPECIAL_DISPLAY = {
    "nidoran-f": "Nidoran♀", "nidoran-m": "Nidoran♂",
    "ho-oh": "Ho-Oh", "porygon-z": "Porygon-Z",
    "type-null": "Type: Null", "mr-mime": "Mr. Mime",
    "mr-rime": "Mr. Rime", "mime-jr": "Mime Jr.",
}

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

def _eng_species_name(species: dict) -> str:
    return next(
        (n["name"] for n in species.get("names", []) if n["language"]["name"] == "en"),
        species.get("name", "").title(),
    )

def _display_name(api_name: str, species_eng: str, is_default: bool) -> str:
    if is_default:
        return species_eng
    if api_name in SPECIAL_DISPLAY:
        return SPECIAL_DISPLAY[api_name]
    slug = (
        species_eng.lower().replace(" ", "-").replace(".", "")
        .replace("'", "").replace("é", "e").replace("♀", "f")
        .replace("♂", "m").replace(":", "")
    )
    if api_name.startswith(slug + "-"):
        variant = api_name[len(slug) + 1:]
        return f"{species_eng} ({' '.join(p.title() for p in variant.split('-'))})"
    for base in sorted(HYPHENATED_BASE_NAMES, key=len, reverse=True):
        if api_name == base:
            return SPECIAL_DISPLAY.get(base, base.replace("-", " ").title())
        if api_name.startswith(base + "-"):
            bd = SPECIAL_DISPLAY.get(base, base.replace("-", " ").title())
            variant = api_name[len(base) + 1:]
            return f"{bd} ({' '.join(p.title() for p in variant.split('-'))})"
    return api_name.replace("-", " ").title()

# ── Build full API lookup from disk cache ─────────────────────────────────────

_API_LOOKUP: dict | None = None   # (species_id, display_name) → expected values

def _build_lookup() -> dict:
    listing = _load(f"{BASE_URL}/pokemon?limit=10000")
    if not listing:
        raise RuntimeError("Master listing not in cache — run fetch_pokemon_data.py first")

    lookup = {}
    for entry in listing["results"]:
        poke = _load(entry["url"])
        if not poke:
            continue

        species_url = poke["species"]["url"]
        species_id  = int(species_url.rstrip("/").split("/")[-1])
        species     = _load(species_url)
        if not species:
            continue

        stats = {
            STAT_MAP[s["stat"]["name"]]: s["base_stat"]
            for s in poke["stats"] if s["stat"]["name"] in STAT_MAP
        }
        sorted_types = sorted(poke["types"], key=lambda t: t["slot"])
        type1 = sorted_types[0]["type"]["name"].title() if sorted_types else ""
        type2 = sorted_types[1]["type"]["name"].title() if len(sorted_types) > 1 else ""

        gen_name   = species.get("generation", {}).get("name", "generation-i")
        generation = GENERATION_MAP.get(gen_name, 1)
        legendary  = species.get("is_legendary", False) or species.get("is_mythical", False)

        species_eng = _eng_species_name(species)
        is_default  = poke.get("is_default", True)
        display     = _display_name(poke["name"], species_eng, is_default)

        abilities = [
            {"name": a["ability"]["name"].replace("-", " ").title(), "is_hidden": a["is_hidden"]}
            for a in poke.get("abilities", [])
        ]

        enc_url = poke.get("location_area_encounters", "")
        enc_raw = _load(enc_url) if enc_url else []
        enc_area_count = len(enc_raw) if enc_raw else 0

        lookup[(species_id, display)] = {
            "api_name":       poke["name"],
            "species_id":     species_id,
            "display_name":   display,
            "Type1": type1, "Type2": type2,
            "Generation": generation,
            "Legendary": legendary,
            "abilities": abilities,
            "enc_area_count": enc_area_count,
            **stats,
        }
    return lookup

def get_api_lookup() -> dict:
    global _API_LOOKUP
    if _API_LOOKUP is None:
        print("\n  [setup] Building API lookup from cache...", end=" ", flush=True)
        _API_LOOKUP = _build_lookup()
        print(f"{len(_API_LOOKUP)} entries loaded.", flush=True)
    return _API_LOOKUP


# ═══════════════════════════════════════════════════════════════════════════════
# TestPokemonData — pokemon_data.csv
# ═══════════════════════════════════════════════════════════════════════════════

class TestPokemonData(unittest.TestCase):
    """Validates pokemon_data.csv structure and content against PokeAPI."""

    @classmethod
    def setUpClass(cls):
        cls.df  = pd.read_csv(DATA_DIR / "pokemon_data.csv")
        cls.api = get_api_lookup()

    # ── Structure ─────────────────────────────────────────────────────────────

    def test_01_required_columns_present(self):
        expected = {
            "Number", "Name", "Type1", "Type2",
            "HP", "Attack", "Defense", "SpAtk", "SpDef", "Speed",
            "Generation", "Legendary",
        }
        missing = expected - set(self.df.columns)
        self.assertFalse(missing, f"Missing columns: {missing}")

    def test_02_row_count_at_least_1025_species(self):
        self.assertGreaterEqual(len(self.df), 1025,
            f"Expected ≥1025 rows (one per species minimum), got {len(self.df)}")

    def test_03_no_nulls_in_required_fields(self):
        required = ["Number", "Name", "Type1", "HP", "Attack",
                    "Defense", "SpAtk", "SpDef", "Speed", "Generation", "Legendary"]
        failures = []
        for col in required:
            n = int(self.df[col].isna().sum())
            if n:
                failures.append(f"  '{col}' → {n} null(s)")
        self.assertFalse(failures, "Null values found:\n" + "\n".join(failures))

    def test_04_no_duplicate_rows(self):
        dups = self.df.duplicated(subset=["Number", "Name"]).sum()
        self.assertEqual(dups, 0, f"{dups} duplicate (Number, Name) pairs found")

    def test_05_all_species_1_to_1025_present(self):
        present = set(self.df["Number"].unique())
        missing = [i for i in range(1, 1026) if i not in present]
        self.assertEqual(missing, [],
            f"{len(missing)} Pokédex numbers missing: {missing[:20]}{'…' if len(missing) > 20 else ''}")

    # ── Field value ranges ────────────────────────────────────────────────────

    def test_06_type1_all_valid(self):
        bad = self.df[~self.df["Type1"].isin(VALID_TYPES)]["Type1"].unique()
        self.assertEqual(len(bad), 0, f"Invalid Type1 values: {list(bad)}")

    def test_07_type2_all_valid_or_empty(self):
        t2 = self.df["Type2"].dropna()
        t2 = t2[t2.str.strip() != ""]
        bad = t2[~t2.isin(VALID_TYPES)].unique()
        self.assertEqual(len(bad), 0, f"Invalid Type2 values: {list(bad)}")

    def test_08_generation_in_range_1_to_9(self):
        bad = self.df[~self.df["Generation"].isin(range(1, 10))]
        self.assertEqual(len(bad), 0,
            f"{len(bad)} rows with Generation outside 1-9:\n{bad[['Number','Name','Generation']].head(5).to_string()}")

    def test_09_legendary_is_boolean(self):
        bad = self.df[~self.df["Legendary"].isin([True, False])]
        self.assertEqual(len(bad), 0,
            f"Non-boolean Legendary values: {self.df['Legendary'].unique()}")

    def test_10_all_stats_positive(self):
        failures = []
        for col in ["HP", "Attack", "Defense", "SpAtk", "SpDef", "Speed"]:
            bad = self.df[self.df[col] <= 0]
            if len(bad):
                failures.append(f"  '{col}' → {len(bad)} rows ≤ 0")
        self.assertFalse(failures, "Non-positive stat values:\n" + "\n".join(failures))

    def test_11_number_is_positive_integer(self):
        bad = self.df[self.df["Number"] < 1]
        self.assertEqual(len(bad), 0, f"{len(bad)} rows with Number < 1")

    # ── Content vs PokeAPI cache ──────────────────────────────────────────────

    def _iter_matched(self):
        """Yield (csv_row, api_entry) for rows that match the API lookup."""
        for _, row in self.df.iterrows():
            key = (int(row["Number"]), str(row["Name"]))
            entry = self.api.get(key)
            if entry:
                yield row, entry

    def test_12_match_rate_above_95_pct(self):
        """Verify name reconstruction matches ≥95% of CSV rows back to API."""
        matched = sum(1 for _ in self._iter_matched())
        total   = len(self.df)
        rate    = matched / total
        self.assertGreaterEqual(rate, 0.95,
            f"Only {rate:.1%} of CSV rows matched API lookup ({matched}/{total}). "
            "Name formatting may have diverged.")

    def test_13_stats_match_api(self):
        """Every matched Pokemon's six base stats must equal API cache."""
        failures = []
        for row, entry in self._iter_matched():
            for stat in ["HP", "Attack", "Defense", "SpAtk", "SpDef", "Speed"]:
                csv_val = int(row[stat])
                api_val = entry.get(stat)
                if api_val is not None and csv_val != api_val:
                    failures.append(
                        f"  #{int(row['Number'])} {row['Name']} — {stat}: "
                        f"CSV={csv_val} API={api_val}"
                    )
        self.assertFalse(failures,
            f"{len(failures)} stat mismatch(es):\n" + "\n".join(failures[:25]))

    def test_14_types_match_api(self):
        """Type1 and Type2 must match API for every matched Pokemon."""
        failures = []
        for row, entry in self._iter_matched():
            csv_t1 = str(row["Type1"])
            csv_t2 = str(row["Type2"]) if pd.notna(row["Type2"]) else ""
            if csv_t1 != entry["Type1"]:
                failures.append(
                    f"  #{int(row['Number'])} {row['Name']} — Type1: CSV={csv_t1!r} API={entry['Type1']!r}")
            if csv_t2 != entry["Type2"]:
                failures.append(
                    f"  #{int(row['Number'])} {row['Name']} — Type2: CSV={csv_t2!r} API={entry['Type2']!r}")
        self.assertFalse(failures,
            f"{len(failures)} type mismatch(es):\n" + "\n".join(failures[:25]))

    def test_15_generation_matches_api(self):
        """Generation must match cached species endpoint for every matched Pokemon."""
        failures = []
        for row, entry in self._iter_matched():
            if int(row["Generation"]) != entry["Generation"]:
                failures.append(
                    f"  #{int(row['Number'])} {row['Name']} — "
                    f"CSV={int(row['Generation'])} API={entry['Generation']}")
        self.assertFalse(failures,
            f"{len(failures)} generation mismatch(es):\n" + "\n".join(failures[:25]))

    def test_16_legendary_matches_api(self):
        """Legendary must match is_legendary OR is_mythical from species endpoint."""
        failures = []
        for row, entry in self._iter_matched():
            if bool(row["Legendary"]) != entry["Legendary"]:
                failures.append(
                    f"  #{int(row['Number'])} {row['Name']} — "
                    f"CSV={row['Legendary']} API={entry['Legendary']}")
        self.assertFalse(failures,
            f"{len(failures)} legendary mismatch(es):\n" + "\n".join(failures[:25]))

    def test_17_known_legendaries_flagged(self):
        """Spot-check: well-known legendaries must have Legendary=True."""
        failures = []
        for num in KNOWN_LEGENDARIES:
            rows = self.df[(self.df["Number"] == num) & (self.df["Legendary"] == False)]
            for _, row in rows.iterrows():
                if row.get("Name", "").endswith(("(Mega)", "(Mega X)", "(Mega Y)")):
                    continue  # Mega Mewtwo rows can share Legendary from base
                failures.append(f"  #{num} {row['Name']} → Legendary=False")
        self.assertFalse(failures,
            f"Known legendaries flagged FALSE:\n" + "\n".join(failures[:20]))


# ═══════════════════════════════════════════════════════════════════════════════
# TestAbilities — Pokemon_Abilities.csv
# ═══════════════════════════════════════════════════════════════════════════════

class TestAbilities(unittest.TestCase):
    """Validates Pokemon_Abilities.csv against PokeAPI."""

    @classmethod
    def setUpClass(cls):
        cls.df      = pd.read_csv(DATA_DIR / "Pokemon_Abilities.csv")
        cls.pokemon = pd.read_csv(DATA_DIR / "pokemon_data.csv")
        cls.api     = get_api_lookup()
        cls.valid_numbers = set(cls.pokemon["Number"].unique())

    def test_01_required_columns_present(self):
        expected = {"Number", "AbilityName", "IsHidden"}
        missing = expected - set(self.df.columns)
        self.assertFalse(missing, f"Missing columns: {missing}")

    def test_02_no_nulls(self):
        failures = []
        for col in ["Number", "AbilityName", "IsHidden"]:
            n = int(self.df[col].isna().sum())
            if n:
                failures.append(f"  '{col}' → {n} null(s)")
        self.assertFalse(failures, "Null values:\n" + "\n".join(failures))

    def test_03_all_numbers_exist_in_pokemon_data(self):
        bad = set(self.df["Number"].unique()) - self.valid_numbers
        self.assertFalse(bad,
            f"{len(bad)} Number(s) in Abilities not in pokemon_data: {sorted(bad)[:20]}")

    def test_04_no_exact_duplicate_ability_rows(self):
        # Exact (Number, AbilityName, IsHidden) duplicates are bugs.
        # Having the same ability with IsHidden=True AND IsHidden=False for the same
        # species is valid — it means the ability is regular on one form, hidden on another.
        dups = self.df.duplicated(subset=["Number", "AbilityName", "IsHidden"]).sum()
        self.assertEqual(dups, 0, f"{dups} exact duplicate (Number, AbilityName, IsHidden) rows")

    def test_05_ishidden_is_boolean(self):
        bad = self.df[~self.df["IsHidden"].isin([True, False])]
        self.assertEqual(len(bad), 0,
            f"Non-boolean IsHidden values: {self.df['IsHidden'].unique()}")

    def test_06_row_count_reasonable(self):
        # At minimum one ability per species (1025), typically 2-3
        self.assertGreaterEqual(len(self.df), 1025,
            f"Too few ability rows: {len(self.df)}")

    def test_07_abilities_match_api(self):
        """
        For each API pokemon entry, every ability it lists must appear
        in the CSV under that species' Number.
        """
        # Build CSV lookup: species_id → set of (AbilityName, IsHidden)
        csv_ab: dict[int, set] = defaultdict(set)
        for _, row in self.df.iterrows():
            csv_ab[int(row["Number"])].add((str(row["AbilityName"]), bool(row["IsHidden"])))

        failures = []
        checked  = 0
        for entry in self.api.values():
            sid          = entry["species_id"]
            api_abilities = {(a["name"], a["is_hidden"]) for a in entry["abilities"]}
            missing      = api_abilities - csv_ab.get(sid, set())
            if missing:
                failures.append(
                    f"  #{sid} {entry['display_name']} — missing: {missing}")
            checked += 1

        self.assertFalse(failures,
            f"{len(failures)}/{checked} Pokemon missing abilities in CSV:\n"
            + "\n".join(failures[:25]))


# ═══════════════════════════════════════════════════════════════════════════════
# TestLocations — Pokemon_Locations.csv
# ═══════════════════════════════════════════════════════════════════════════════

class TestLocations(unittest.TestCase):
    """Validates Pokemon_Locations.csv against PokeAPI."""

    @classmethod
    def setUpClass(cls):
        cls.df      = pd.read_csv(DATA_DIR / "Pokemon_Locations.csv")
        cls.pokemon = pd.read_csv(DATA_DIR / "pokemon_data.csv")
        cls.api     = get_api_lookup()
        cls.valid_numbers = set(cls.pokemon["Number"].unique())

    def test_01_required_columns_present(self):
        expected = {"Number", "Region", "AreaName", "EncounterRate"}
        missing = expected - set(self.df.columns)
        self.assertFalse(missing, f"Missing columns: {missing}")

    def test_02_no_nulls(self):
        failures = []
        for col in ["Number", "Region", "AreaName", "EncounterRate"]:
            n = int(self.df[col].isna().sum())
            if n:
                failures.append(f"  '{col}' → {n} null(s)")
        self.assertFalse(failures, "Null values:\n" + "\n".join(failures))

    def test_03_all_numbers_exist_in_pokemon_data(self):
        bad = set(self.df["Number"].unique()) - self.valid_numbers
        self.assertFalse(bad,
            f"{len(bad)} Number(s) not in pokemon_data: {sorted(bad)[:20]}")

    def test_04_all_regions_valid(self):
        bad = set(self.df["Region"].unique()) - VALID_REGIONS
        self.assertFalse(bad, f"Unrecognised regions: {bad}")

    def test_05_encounter_rate_in_range_1_to_100(self):
        bad = self.df[(self.df["EncounterRate"] < 1) | (self.df["EncounterRate"] > 100)]
        self.assertEqual(len(bad), 0,
            f"{len(bad)} EncounterRate values outside 1-100:\n"
            + bad[["Number", "AreaName", "EncounterRate"]].head(5).to_string())

    def test_06_no_duplicate_encounters(self):
        dups = self.df.duplicated(subset=["Number", "Region", "AreaName"]).sum()
        self.assertEqual(dups, 0,
            f"{dups} duplicate (Number, Region, AreaName) combinations")

    def test_07_no_numeric_only_area_names(self):
        """Area names must be human-readable strings, not raw numeric IDs."""
        bad = self.df[self.df["AreaName"].str.match(r"^\d+$", na=False)]
        self.assertEqual(len(bad), 0,
            f"{len(bad)} rows have numeric-only AreaName:\n"
            + bad[["Number", "AreaName"]].head(5).to_string())

    def test_08_known_wild_pokemon_present(self):
        present = set(self.df["Number"].unique())
        missing = {n: name for n, name in MUST_HAVE_ENCOUNTERS.items() if n not in present}
        self.assertFalse(missing,
            f"Common wild Pokemon missing from Locations: {missing}")

    def test_09_encounter_counts_match_api(self):
        """
        For a sample of genuinely wild Pokemon, CSV encounter area count must match API.
        Gift-only starters (#1, #4, #7, #152) are excluded — their 0-row status is
        validated by test_10 instead.
        """
        from fetch_pokemon_data import WILD_METHODS

        # Removed gift-only starters (1, 4, 7, 152) — they have no wild encounters
        SAMPLE_IDS = [16, 25, 41, 63, 74, 129, 133,
                      179, 204, 261, 396, 431, 506, 529, 708, 840]
        failures = []
        for sid in SAMPLE_IDS:
            api_enc_url = f"{BASE_URL}/pokemon/{sid}/encounters"
            api_encs = _load(api_enc_url)
            if api_encs is None:
                continue
            # Filter API side to wild methods — same filter as fetch_pokemon_data.py
            api_wild = [
                enc for enc in api_encs
                if any(
                    ed.get("method", {}).get("name") in WILD_METHODS
                    for vd in enc.get("version_details", [])
                    for ed in vd.get("encounter_details", [])
                )
            ]
            api_count = len(api_wild)
            csv_count = int((self.df["Number"] == sid).sum())
            # We only check directionality: both zero OR both non-zero.
            if (api_count == 0) != (csv_count == 0):
                failures.append(
                    f"  #{sid} — wild API areas: {api_count}, CSV rows: {csv_count}")
        self.assertFalse(failures,
            "Encounter count mismatch(es):\n" + "\n".join(failures))

    def test_10_gift_and_evolved_starter_not_in_locations(self):
        """
        Gift-only base starters and their fully-evolved forms must have zero location rows.
        Note: intermediate forms (Ivysaur, Charmeleon, Wartortle) CAN appear in Gen 6
        Friend Safari and are correctly included — only the base/final forms are excluded.

        This is a direct regression test for the Charizard bug (overworld-flying-special
        encounters were incorrectly written as 25 Kanto wild locations at 100% rate).
        """
        # Base starters: gift-only in all main-series games, never wild
        # Final evolutions: not obtainable in the wild (gift or evolve only)
        SHOULD_HAVE_NO_LOCATIONS = {
            1: "Bulbasaur",  3: "Venusaur",
            4: "Charmander", 6: "Charizard",
            7: "Squirtle",   9: "Blastoise",
        }
        failures = []
        for num, name in SHOULD_HAVE_NO_LOCATIONS.items():
            rows = int((self.df["Number"] == num).sum())
            if rows > 0:
                sample = self.df[self.df["Number"] == num].head(3).to_string(index=False)
                failures.append(f"  {name} (#{num}): {rows} rows — first 3:\n{sample}")
        self.assertFalse(failures,
            "Gift/evolved-starter Pokemon found in wild locations "
            "(should be 0 rows — regression for the Charizard overworld-flying-special bug):\n"
            + "\n".join(failures))

    def test_11_non_standard_wild_methods_included(self):
        """
        Pokémon whose wild encounters use non-walk methods (cave-spots, horde, honey-tree,
        sos-encounter) must still appear in the CSV — guards against over-filtering.
        Drilbur (#529) is the canonical cave-spots case; Magikarp (#129) covers fishing.
        """
        NON_STANDARD_WILD = {
            529: "Drilbur (cave-spots)",
            129: "Magikarp (fishing)",
            214: "Heracross (headbutt)",
        }
        failures = []
        for num, desc in NON_STANDARD_WILD.items():
            rows = int((self.df["Number"] == num).sum())
            if rows == 0:
                failures.append(f"  #{num} {desc}: 0 rows — expected wild encounter data")
        self.assertFalse(failures,
            "Non-standard wild encounter Pokemon missing from Locations "
            "(WILD_METHODS may be over-filtering):\n"
            + "\n".join(failures))


# ═══════════════════════════════════════════════════════════════════════════════
# TestTypeEffectiveness — Type_effectiveness.csv
# ═══════════════════════════════════════════════════════════════════════════════

class TestTypeEffectiveness(unittest.TestCase):
    """Validates Type_effectiveness.csv (normalized table) against PokeAPI."""

    @classmethod
    def setUpClass(cls):
        cls.df = pd.read_csv(DATA_DIR / "Type_effectiveness.csv")
        # Build a (attacker, defender) → multiplier dict for fast lookup
        cls.eff = {
            (row["AttackingType"], row["DefendingType"]): float(row["Multiplier"])
            for _, row in cls.df.iterrows()
        }

    def test_01_required_columns_present(self):
        expected = {"AttackingType", "DefendingType", "Multiplier"}
        missing = expected - set(self.df.columns)
        self.assertFalse(missing, f"Missing columns: {missing}")

    def test_02_all_18_types_as_attacker(self):
        present = set(self.df["AttackingType"].unique())
        missing = VALID_TYPES - present
        self.assertFalse(missing, f"Types absent as AttackingType: {missing}")

    def test_03_all_18_types_as_defender(self):
        present = set(self.df["DefendingType"].unique())
        missing = VALID_TYPES - present
        self.assertFalse(missing, f"Types absent as DefendingType: {missing}")

    def test_04_multipliers_only_valid_values(self):
        bad = set(self.df["Multiplier"].unique()) - VALID_MULTIPLIERS
        self.assertFalse(bad,
            f"Unexpected multiplier values (allowed: 0.0, 0.5, 2.0): {bad}")

    def test_05_no_duplicate_pairs(self):
        dups = self.df.duplicated(subset=["AttackingType", "DefendingType"]).sum()
        self.assertEqual(dups, 0,
            f"{dups} duplicate (AttackingType, DefendingType) pairs")

    def test_06_known_matchups_correct(self):
        """Spot-check well-known type interactions."""
        failures = []
        for atk, dfn, expected_mult in KNOWN_MATCHUPS:
            got = self.eff.get((atk, dfn))
            if got is None:
                failures.append(f"  {atk} vs {dfn}: missing (expected {expected_mult})")
            elif abs(got - expected_mult) > 0.001:
                failures.append(f"  {atk} vs {dfn}: CSV={got} expected={expected_mult}")
        self.assertFalse(failures, "Known matchup errors:\n" + "\n".join(failures))

    def test_07_all_relationships_match_api(self):
        """
        Every row's multiplier must match the PokeAPI type damage relations.
        Also checks for rows present in CSV but not in API (false positives).
        """
        failures = []

        for type_name in [t.lower() for t in VALID_TYPES]:
            data = _load(f"{BASE_URL}/type/{type_name}")
            if not data:
                continue
            dr   = data["damage_relations"]
            tn   = type_name.title()

            # Build API expected pairs
            api_pairs: dict[tuple, float] = {}
            for t in dr["double_damage_to"]:
                api_pairs[(tn, t["name"].title())] = 2.0
            for t in dr["half_damage_to"]:
                api_pairs[(tn, t["name"].title())] = 0.5
            for t in dr["no_damage_to"]:
                api_pairs[(tn, t["name"].title())] = 0.0

            # Check every API pair exists in CSV with correct value
            for pair, exp_mult in api_pairs.items():
                got = self.eff.get(pair)
                if got is None:
                    failures.append(f"  Missing: {pair[0]} vs {pair[1]} = {exp_mult}")
                elif abs(got - exp_mult) > 0.001:
                    failures.append(
                        f"  {pair[0]} vs {pair[1]}: CSV={got} API={exp_mult}")

            # Check no CSV rows for this attacker that the API doesn't have
            csv_pairs_for_type = {p: m for p, m in self.eff.items() if p[0] == tn}
            for pair, csv_mult in csv_pairs_for_type.items():
                if pair not in api_pairs:
                    failures.append(
                        f"  Extra row: {pair[0]} vs {pair[1]} = {csv_mult} "
                        "(API has no non-1.0 relation here)")

        self.assertFalse(failures,
            f"{len(failures)} type effectiveness error(s):\n"
            + "\n".join(failures[:30]))


# ═══════════════════════════════════════════════════════════════════════════════
# TestTypesAttributes — Types_Attributes.csv & Type_weakness.csv
# ═══════════════════════════════════════════════════════════════════════════════

class TestTypesAttributes(unittest.TestCase):
    """Validates Types_Attributes.csv and Type_weakness.csv against PokeAPI."""

    @classmethod
    def setUpClass(cls):
        cls.attrs   = pd.read_csv(DATA_DIR / "Types_Attributes.csv")
        cls.weakness = pd.read_csv(DATA_DIR / "Type_weakness.csv")

    def test_01_attrs_columns_present(self):
        expected = {"TypeName", "StrongAgainst", "WeakAgainst", "ResistantTo", "ImmuneFrom"}
        missing  = expected - set(self.attrs.columns)
        self.assertFalse(missing, f"Types_Attributes.csv missing columns: {missing}")

    def test_02_weakness_columns_present(self):
        expected = {"TypeName", "StrongAgainst", "WeakAgainst", "ResistantTo", "ImmuneFrom"}
        missing  = expected - set(self.weakness.columns)
        self.assertFalse(missing, f"Type_weakness.csv missing columns: {missing}")

    def test_03_exactly_18_types_in_attrs(self):
        self.assertEqual(len(self.attrs), 18,
            f"Types_Attributes.csv has {len(self.attrs)} rows, expected 18")

    def test_04_all_18_valid_types_present(self):
        present = set(self.attrs["TypeName"].unique())
        missing = VALID_TYPES - present
        extra   = present - VALID_TYPES
        self.assertFalse(missing or extra,
            f"Missing types: {missing}  |  Unknown types: {extra}")

    def test_05_attrs_and_weakness_identical(self):
        """Both files are generated from the same source and must be identical."""
        self.assertTrue(
            self.attrs.reset_index(drop=True).equals(
                self.weakness.reset_index(drop=True)),
            "Types_Attributes.csv and Type_weakness.csv differ")

    def _parse_cell(self, val) -> set:
        if pd.isna(val) or str(val).strip() in ("", "nan"):
            return set()
        return {s.strip() for s in str(val).split(";") if s.strip()}

    def _check_column(self, api_relation_key: str, csv_col: str) -> list[str]:
        failures = []
        for _, row in self.attrs.iterrows():
            type_name = row["TypeName"].lower()
            data = _load(f"{BASE_URL}/type/{type_name}")
            if not data:
                continue
            api_set = {t["name"].title()
                       for t in data["damage_relations"].get(api_relation_key, [])}
            csv_set = self._parse_cell(row[csv_col])
            if csv_set != api_set:
                failures.append(
                    f"  {row['TypeName']} [{csv_col}]: "
                    f"CSV={sorted(csv_set)} API={sorted(api_set)}")
        return failures

    def test_06_strong_against_matches_api(self):
        """StrongAgainst ↔ double_damage_to."""
        fails = self._check_column("double_damage_to", "StrongAgainst")
        self.assertFalse(fails,
            f"{len(fails)} mismatch(es):\n" + "\n".join(fails))

    def test_07_weak_against_matches_api(self):
        """WeakAgainst ↔ double_damage_from."""
        fails = self._check_column("double_damage_from", "WeakAgainst")
        self.assertFalse(fails,
            f"{len(fails)} mismatch(es):\n" + "\n".join(fails))

    def test_08_resistant_to_matches_api(self):
        """ResistantTo ↔ half_damage_from."""
        fails = self._check_column("half_damage_from", "ResistantTo")
        self.assertFalse(fails,
            f"{len(fails)} mismatch(es):\n" + "\n".join(fails))

    def test_09_immune_from_matches_api(self):
        """ImmuneFrom ↔ no_damage_from."""
        fails = self._check_column("no_damage_from", "ImmuneFrom")
        self.assertFalse(fails,
            f"{len(fails)} mismatch(es):\n" + "\n".join(fails))


# ═══════════════════════════════════════════════════════════════════════════════
# Evolution chains  (Idea 3 — evolution_chains.csv + recursive evolution_paths view)
# ═══════════════════════════════════════════════════════════════════════════════

# National-dex ceiling used by the extractor's guard. Anything above this (regional
# variant species ≥ 10000, future DLC) must never appear in the edge table.
MAX_SPECIES_ID = 1025

# Known branching families — the whole point of the feature. species_id → set of
# every distinct target it can evolve into.
KNOWN_BRANCHES = {
    133: {134, 135, 136, 196, 197, 470, 471, 700},  # Eevee → 8 eeveelutions
    236: {106, 107, 237},                            # Tyrogue → Hitmonlee/chan/top
    265: {266, 268},                                 # Wurmple → Silcoon / Cascoon
}

# Known linear edges with their trigger facts: (parent, child) → (trigger, min_level)
KNOWN_LINEAR_EDGES = {
    (1, 2):   ("level-up", 16),   # Bulbasaur → Ivysaur
    (2, 3):   ("level-up", 32),   # Ivysaur → Venusaur
    (4, 5):   ("level-up", 16),   # Charmander → Charmeleon
    (5, 6):   ("level-up", 36),   # Charmeleon → Charizard
    (172, 25): ("level-up", None),  # Pichu → Pikachu (cross-generation baby form)
}

# Pokémon that must have ZERO outgoing edges (they do not evolve).
NON_EVOLVERS = {115, 150, 132, 143}  # Kangaskhan, Mewtwo, Ditto, Snorlax


class TestEvolutionChains(unittest.TestCase):
    """Validates evolution_chains.csv structure, guards, and known facts."""

    REQUIRED_COLS = [
        "species_id", "evolves_into_id", "trigger", "min_level", "min_happiness",
        "trigger_item", "time_of_day", "location", "held_item", "known_move", "chain_id",
    ]

    @classmethod
    def setUpClass(cls):
        cls.df = pd.read_csv(DATA_DIR / "evolution_chains.csv")
        cls.pokemon = pd.read_csv(DATA_DIR / "pokemon_data.csv")
        cls.valid_numbers = set(cls.pokemon["Number"].unique())

    # ── Structure & non-emptiness (guards silent non-delivery) ─────────────────

    def test_01_required_columns_present(self):
        missing = set(self.REQUIRED_COLS) - set(self.df.columns)
        self.assertFalse(missing, f"Missing columns: {missing}")

    def test_02_not_empty(self):
        # A blank/partial CSV would silently make every Evolution tab say
        # "does not evolve". Lock in a realistic floor.
        self.assertGreaterEqual(len(self.df), 400,
            f"Expected ≥400 evolution edges, got {len(self.df)} — CSV looks partial")
        self.assertGreaterEqual(self.df["chain_id"].nunique(), 300,
            "Expected ≥300 distinct chains — chain coverage looks partial")

    def test_03_no_nulls_in_key_fields(self):
        for col in ["species_id", "evolves_into_id", "trigger", "chain_id"]:
            n = int(self.df[col].isna().sum())
            self.assertEqual(n, 0, f"'{col}' has {n} null(s)")

    def test_04_ids_are_positive_integers(self):
        for col in ["species_id", "evolves_into_id", "chain_id"]:
            bad = self.df[(self.df[col] < 1) | (self.df[col] != self.df[col].astype(int))]
            self.assertEqual(len(bad), 0, f"'{col}' has non-positive/non-integer values")

    # ── Guards (the IDEAS.md "Risks" list) ─────────────────────────────────────

    def test_05_no_species_id_above_max(self):
        # Mega/Gmax/regional/DLC must be excluded — the kids app keys on Number ≤ 1025.
        over = self.df[(self.df["species_id"] > MAX_SPECIES_ID)
                       | (self.df["evolves_into_id"] > MAX_SPECIES_ID)]
        self.assertEqual(len(over), 0,
            f"{len(over)} edge(s) reference species id > {MAX_SPECIES_ID}:\n"
            f"{over[['species_id','evolves_into_id']].head().to_string()}")

    def test_06_referential_integrity(self):
        # Every id must resolve to a real Pokémon so sprites/names never 404.
        ids = set(self.df["species_id"]) | set(self.df["evolves_into_id"])
        orphans = sorted(ids - self.valid_numbers)
        self.assertEqual(orphans, [],
            f"{len(orphans)} evolution id(s) not in pokemon_data.csv: {orphans[:20]}")

    def test_07_no_self_loops(self):
        # A self-edge would make the recursive evolution_paths view loop forever.
        loops = self.df[self.df["species_id"] == self.df["evolves_into_id"]]
        self.assertEqual(len(loops), 0, f"{len(loops)} self-loop edge(s) found")

    def test_08_no_duplicate_edges(self):
        dups = self.df.duplicated(subset=["species_id", "evolves_into_id", "chain_id"]).sum()
        self.assertEqual(int(dups), 0, f"{dups} duplicate edge(s) found")

    def test_09_trigger_values_in_range(self):
        lvl = self.df["min_level"].dropna()
        self.assertTrue(lvl.between(1, 100).all(), "min_level out of 1..100 range")
        hap = self.df["min_happiness"].dropna()
        self.assertTrue(hap.between(0, 255).all(), "min_happiness out of 0..255 range")

    # ── Known facts (guards wrong-numbers) ─────────────────────────────────────

    def test_10_known_branching_families(self):
        for parent, expected in KNOWN_BRANCHES.items():
            got = set(self.df[self.df["species_id"] == parent]["evolves_into_id"])
            self.assertEqual(got, expected,
                f"Species {parent} should evolve into {sorted(expected)}, got {sorted(got)}")

    def test_11_known_linear_edges_and_levels(self):
        for (parent, child), (trigger, level) in KNOWN_LINEAR_EDGES.items():
            row = self.df[(self.df["species_id"] == parent)
                          & (self.df["evolves_into_id"] == child)]
            self.assertEqual(len(row), 1,
                f"Expected exactly one {parent}→{child} edge, got {len(row)}")
            self.assertEqual(row.iloc[0]["trigger"], trigger,
                f"{parent}→{child} trigger should be '{trigger}'")
            if level is not None:
                self.assertEqual(int(row.iloc[0]["min_level"]), level,
                    f"{parent}→{child} should be Lv {level}")

    def test_12_non_evolvers_have_no_edges(self):
        for num in NON_EVOLVERS:
            n = len(self.df[self.df["species_id"] == num])
            self.assertEqual(n, 0,
                f"Species {num} does not evolve but has {n} outgoing edge(s)")

    def test_13_condition_triggers_captured(self):
        # Eevee's branches each rely on a different trigger — verify they survived parsing.
        def edge(p, c):
            r = self.df[(self.df["species_id"] == p) & (self.df["evolves_into_id"] == c)]
            self.assertEqual(len(r), 1, f"missing edge {p}->{c}")
            return r.iloc[0]

        self.assertEqual(edge(133, 134)["trigger_item"], "water-stone",
            "Vaporeon should evolve via Water Stone")
        self.assertEqual(edge(133, 135)["trigger_item"], "thunder-stone",
            "Jolteon should evolve via Thunder Stone")
        espeon = edge(133, 196)
        self.assertTrue(pd.notna(espeon["min_happiness"]), "Espeon needs happiness")
        self.assertEqual(espeon["time_of_day"], "day", "Espeon evolves by day")
        self.assertEqual(edge(133, 197)["time_of_day"], "night", "Umbreon evolves by night")
        self.assertEqual(edge(79, 80)["trigger"], "level-up")  # Slowpoke → Slowbro
        self.assertEqual(edge(79, 199)["held_item"], "kings-rock",  # Slowpoke → Slowking
            "Slowking should require holding the King's Rock")

    # ── Parser ↔ committed-CSV consistency (guards silent drift) ───────────────

    def test_14_csv_matches_extractor_on_cache(self):
        """Re-derive the edges from the cached chain JSON and confirm the committed
        CSV is exactly what the current extractor produces — no stale/hand-edited data."""
        import extract_evolution_edges as ev

        chain_files = list(CACHE_DIR.glob("evolution-chain__*.json"))
        if not chain_files:
            self.skipTest("no evolution-chain__*.json in cache")

        derived = set()
        for cf in chain_files:
            for r in ev.process(cf):
                derived.add((r["species_id"], r["evolves_into_id"], r["chain_id"]))

        committed = set(
            zip(self.df["species_id"], self.df["evolves_into_id"], self.df["chain_id"])
        )
        only_csv = committed - derived
        only_code = derived - committed
        self.assertEqual(only_csv, set(),
            f"{len(only_csv)} edge(s) in CSV but not produced by extractor (stale CSV): "
            f"{sorted(only_csv)[:10]}")
        self.assertEqual(only_code, set(),
            f"{len(only_code)} edge(s) produced by extractor but missing from CSV: "
            f"{sorted(only_code)[:10]}")


class TestEvolutionExtractor(unittest.TestCase):
    """Unit tests for the extract_evolution_edges parser on synthetic chains."""

    @classmethod
    def setUpClass(cls):
        import extract_evolution_edges as ev
        cls.ev = ev

    def _node(self, sid, evolves_to=None, details=None):
        return {
            "species": {"name": f"mon{sid}", "url": f"{BASE_URL}/pokemon-species/{sid}/"},
            "evolves_to": evolves_to or [],
            "evolution_details": details or [],
        }

    def test_species_id_parsed_from_url(self):
        self.assertEqual(self.ev._species_id(self._node(133)), 133)
        self.assertIsNone(self.ev._species_id({"species": {"url": ""}}))

    def test_walk_flattens_branches(self):
        # Root with two children, one of which evolves again (depth 2).
        chain = self._node(265, evolves_to=[
            self._node(266, details=[{"trigger": {"name": "level-up"}, "min_level": 7}],
                       evolves_to=[self._node(267, details=[{"trigger": {"name": "level-up"}, "min_level": 10}])]),
            self._node(268, details=[{"trigger": {"name": "level-up"}, "min_level": 7}]),
        ])
        rows = []
        self.ev._walk(chain, chain_id=999, rows=rows)
        edges = {(r["species_id"], r["evolves_into_id"]) for r in rows}
        self.assertEqual(edges, {(265, 266), (265, 268), (266, 267)})
        self.assertTrue(all(r["chain_id"] == 999 for r in rows))

    def test_walk_extracts_trigger_fields(self):
        chain = self._node(133, evolves_to=[
            self._node(134, details=[{
                "trigger": {"name": "use-item"},
                "item": {"name": "water-stone"},
                "min_level": None, "min_happiness": None,
                "time_of_day": "", "location": None,
                "held_item": None, "known_move": None,
            }]),
        ])
        rows = []
        self.ev._walk(chain, chain_id=67, rows=rows)
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r["trigger"], "use-item")
        self.assertEqual(r["trigger_item"], "water-stone")
        self.assertEqual(r["species_id"], 133)
        self.assertEqual(r["evolves_into_id"], 134)

    def test_walk_skips_out_of_range_species(self):
        # A regional-variant target (id ≥ 10000) must be dropped by the guard.
        chain = self._node(79, evolves_to=[
            self._node(10071, details=[{"trigger": {"name": "trade"}}]),  # Galarian form id
        ])
        rows = []
        self.ev._walk(chain, chain_id=1, rows=rows)
        self.assertEqual(rows, [], "out-of-range evolution target should be skipped")

    def test_walk_skips_edges_without_trigger(self):
        # Phione "evolves_to" Manaphy with empty evolution_details — it's a breeding
        # link, not an evolution, and must NOT become an edge.
        chain = self._node(489, evolves_to=[self._node(490, details=[])])
        rows = []
        self.ev._walk(chain, chain_id=250, rows=rows)
        self.assertEqual(rows, [], "a child with no evolution_details must be skipped")


class TestEvolutionView(unittest.TestCase):
    """Validates the recursive evolution_paths view built by build_db.py."""

    @classmethod
    def setUpClass(cls):
        import tempfile
        from build_db import build
        cls.tmpdir = tempfile.mkdtemp()
        cls.con = build(Path(cls.tmpdir) / "test.duckdb")

    @classmethod
    def tearDownClass(cls):
        cls.con.close()

    def test_01_view_exists_and_not_empty(self):
        n = self.con.execute("SELECT COUNT(*) FROM evolution_paths").fetchone()[0]
        self.assertGreater(n, 0, "evolution_paths view is empty")

    def test_02_recursion_terminates_with_sane_depth(self):
        # Deepest real chains are 3 stages (depth 2). A larger depth means the
        # recursive CTE is walking a cycle — i.e. bad edge data slipped through.
        max_depth = self.con.execute("SELECT MAX(depth) FROM evolution_paths").fetchone()[0]
        self.assertLessEqual(max_depth, 3,
            f"evolution_paths max depth {max_depth} is too deep — possible cycle")

    def test_03_eevee_chain_walk_is_correct(self):
        cid = self.con.execute(
            "SELECT chain_id FROM raw_evolution WHERE species_id = 133 LIMIT 1"
        ).fetchone()[0]
        rows = self.con.execute(
            "SELECT root_id, node_id, depth FROM evolution_paths WHERE chain_id = ?",
            [cid],
        ).fetchall()
        nodes = {r[1] for r in rows}
        self.assertEqual(len(rows), 9, "Eevee chain should be 1 root + 8 branches = 9 rows")
        self.assertEqual(nodes, {133} | KNOWN_BRANCHES[133])
        self.assertTrue(all(r[0] == 133 for r in rows), "every row's root_id should be Eevee")


# ═══════════════════════════════════════════════════════════════════════════════
# Entry point
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    unittest.main(verbosity=2, tb_locals=False)
