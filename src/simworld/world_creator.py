"""Phase 12 (Steps 12.1, 12.2, 12.4, 12.5): World Generation Interface & Quality Control.

Provides:
  - Step 12.1: Deterministic application of 8-parameter WorldGenerationConfig onto Year-0 worldgen.
  - Step 12.2: Rich Year-0 World Preview payload (world map, biomes, initial settlements,
    civilizations, major geographical features) before simulation starts.
  - Step 12.4: Unified 6-category Generation Validation Report (canon violations, invalid
    geographical placements, broken relationships, missing dependencies, duplicate entities,
    invalid historical references).
  - Step 12.5: Strict Save Gate persisting validated initial world state for Live Simulation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import random
from typing import Any
import uuid

from simworld.ancients import validate_ancient_provenance
from simworld.arcane_research import validate_world_magical_discoveries
from simworld.canon import CanonRegistry, CanonValidator
from simworld.config import GeographyProfile, WorldGenerationConfig, WorldSizePreset
from simworld.engine import SimulationEngine
from simworld.history import HistoricalConsistencyValidator
from simworld.models import Biome
from simworld.persistence import SessionStore, serialize_engine_state
from simworld.politics import PoliticalProfile
from simworld.religion import validate_world_religions
from simworld.world_map import CanonGeographyPin, generate_world_map
from simworld.worldgen import clamp


@dataclass
class WorldQualityIssue:
    """Single quality-control diagnostic produced by validate_generated_world (Step 12.4)."""

    category: str  # canon_violations | invalid_geographical_placements | broken_relationships | missing_dependencies | duplicate_entities | invalid_historical_references
    severity: str  # ERROR | WARNING
    code: str
    entity_type: str
    entity_id: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {
            "category": self.category,
            "severity": self.severity,
            "code": self.code,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "message": self.message,
        }


@dataclass
class WorldQualityReport:
    """Six-category Generation Validation Report gating Save & Live Simulation (Step 12.4)."""

    valid: bool
    error_count: int
    warning_count: int
    issues: list[WorldQualityIssue] = field(default_factory=list)
    category_counts: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "category_counts": dict(self.category_counts),
            "issues": [i.to_dict() for i in self.issues],
        }


ALL_QUALITY_CATEGORIES: tuple[str, ...] = (
    "canon_violations",
    "invalid_geographical_placements",
    "broken_relationships",
    "missing_dependencies",
    "duplicate_entities",
    "invalid_historical_references",
)


# ---------------------------------------------------------------------------
# Step 12.1 — Configured World Generation
# ---------------------------------------------------------------------------

def _apply_geography_profile_to_map(world: Any, profile: GeographyProfile, rng: random.Random) -> None:
    """Adjust non-pinned tile biomes/climate subtly to reflect user's GeographyProfile choice."""
    wm = world.world_map
    if wm is None or profile == GeographyProfile.BALANCED:
        return

    pinned_coords: set[tuple[int, int]] = set()
    for pin in getattr(wm, "canon_pins", ()):
        r = max(1, int(pin.radius))
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if dx * dx + dy * dy <= r * r:
                    pinned_coords.add((int(pin.x) + dx, int(pin.y) + dy))

    for tile in wm.tiles:
        if not tile.habitable or (tile.x, tile.y) in pinned_coords:
            continue
        if profile == GeographyProfile.VERDANT and tile.biome in (Biome.PLAINS, Biome.TUNDRA):
            tile.rainfall = round(min(1.0, tile.rainfall + 0.14), 3)
            if rng.random() < 0.30:
                tile.biome = Biome.FOREST
        elif profile == GeographyProfile.HIGHLAND and tile.biome == Biome.PLAINS:
            tile.elevation = round(min(0.95, tile.elevation + 0.12), 3)
            if tile.elevation >= 0.72 and rng.random() < 0.28:
                tile.biome = Biome.UNDERGROUND
        elif profile == GeographyProfile.ARID_VOLCANIC and tile.biome in (Biome.FOREST, Biome.PLAINS):
            tile.temperature = round(tile.temperature + 4.5, 2)
            tile.rainfall = round(max(0.05, tile.rainfall - 0.16), 3)
            if tile.x >= int(wm.width * 0.55) and rng.random() < 0.25:
                tile.biome = Biome.VOLCANIC
        elif profile == GeographyProfile.ARCHIPELAGO and tile.biome == Biome.PLAINS:
            edge_dist = min(tile.x, tile.y, wm.width - 1 - tile.x, wm.height - 1 - tile.y)
            if edge_dist <= max(6, wm.width // 6) and rng.random() < 0.35:
                tile.biome = Biome.COASTAL


def _rescale_world_for_size_preset(engine: SimulationEngine, gen_config: WorldGenerationConfig) -> None:
    """If world_size != STANDARD (60x60), regenerate map at target size and rescale coordinates cleanly."""
    if gen_config.world_size == WorldSizePreset.STANDARD:
        return

    w = engine.world
    new_w, new_h = gen_config.map_width, gen_config.map_height
    scale_x = new_w / 60.0
    scale_y = new_h / 60.0
    w.map_width = new_w
    w.map_height = new_h
    w.danger_corridor_x = round(w.danger_corridor_x * scale_x, 1)

    # Rescale canon pins proportionally so geography checks stay valid on COMPACT/LARGE maps
    scaled_pins: list[CanonGeographyPin] = []
    if w.world_map is not None:
        for pin in getattr(w.world_map, "canon_pins", ()):
            scaled_pins.append(
                CanonGeographyPin(
                    id=pin.id,
                    name=pin.name,
                    x=max(2, min(new_w - 3, int(round(pin.x * scale_x)))),
                    y=max(2, min(new_h - 3, int(round(pin.y * scale_y)))),
                    radius=max(1, int(round(pin.radius * min(scale_x, scale_y)))),
                    biome=pin.biome,
                    landform=pin.landform,
                    min_elevation=pin.min_elevation,
                    max_elevation=pin.max_elevation,
                    lock_biome=pin.lock_biome,
                    ensure_resources=dict(pin.ensure_resources),
                )
            )
    w.world_map = generate_world_map(
        seed=gen_config.world_seed,
        width=new_w,
        height=new_h,
        canon_pins=scaled_pins,
    )
    w.danger_corridor_x = w.world_map.danger_corridor_x

    def _clamp_xy(x: float, y: float) -> tuple[float, float]:
        return (
            round(clamp(x * scale_x, 2.0, float(new_w - 3)), 1),
            round(clamp(y * scale_y, 2.0, float(new_h - 3)), 1),
        )

    for r in w.regions.values():
        r.x, r.y = _clamp_xy(r.x, r.y)
    for s in w.settlements.values():
        s.x, s.y = _clamp_xy(s.x, s.y)
    for d in w.dungeons.values():
        d.x, d.y = _clamp_xy(d.x, d.y)
    for aset in w.ancient_settlements.values():
        aset.x, aset.y = _clamp_xy(aset.x, aset.y)  # type: ignore[attr-defined]
    for ll in w.ley_lines:
        ll.points = [_clamp_xy(px, py) for px, py in ll.points]
    w.ley_nexuses = [(*_clamp_xy(nx, ny), label) for nx, ny, label in w.ley_nexuses]


def build_configured_engine(gen_config: WorldGenerationConfig) -> SimulationEngine:
    """Create and initialize a Year-0 SimulationEngine honoring all 8 WorldGenerationConfig knobs."""
    sim_cfg = gen_config.to_simulation_config()
    engine = SimulationEngine(sim_cfg)
    engine.initialize()

    w = engine.world
    knob_rng = random.Random(gen_config.world_seed ^ 0x5A17C0DE)

    # 1. World size & geography profile
    _rescale_world_for_size_preset(engine, gen_config)
    _apply_geography_profile_to_map(w, gen_config.geography_profile, knob_rng)

    # 2. Population density
    if abs(gen_config.population_density - 1.0) > 1e-3:
        for s in w.living_settlements():
            s.population = max(40, int(round(s.population * gen_config.population_density)))
            s.food = round(max(120.0, s.food * gen_config.population_density), 1)

    # 3. Magical prevalence
    if abs(gen_config.magical_prevalence - 1.0) > 1e-3:
        for ll in w.ley_lines:
            ll.power = round(clamp(ll.power * gen_config.magical_prevalence, 0.35, 1.85), 2)
        for s in w.living_settlements():
            s.arcane_level = round(clamp(s.arcane_level * gen_config.magical_prevalence, 0.0, 10.0), 2)
        for inst in w.arcane_institutions.values():
            inst.research_capacity = round(clamp(inst.research_capacity * gen_config.magical_prevalence, 0.5, 10.0), 2)  # type: ignore[attr-defined]

    # 4. Ancient civilization density (trim secondary ruins when < 0.75 while keeping 4 canonical capitals intact)
    if gen_config.ancient_civ_density < 0.75:
        keep_secondary = 0 if gen_config.ancient_civ_density < 0.45 else 1
        for cid, civ in sorted(w.ancient_civilizations.items()):
            sec_as_ids = list(civ.ancient_settlement_ids[1:])
            drop_as = sec_as_ids[keep_secondary:]
            for asid in drop_as:
                aset = w.ancient_settlements.pop(asid, None)
                if asid in civ.ancient_settlement_ids:
                    civ.ancient_settlement_ids.remove(asid)
                if aset is not None and aset.ruin_dungeon_id is not None:  # type: ignore[attr-defined]
                    rdid = aset.ruin_dungeon_id  # type: ignore[attr-defined]
                    w.dungeons.pop(rdid, None)
                    if rdid in civ.ruin_ids:
                        civ.ruin_ids.remove(rdid)
                    for aid in list(civ.artifact_ids):
                        art = w.artifacts.get(aid)
                        if art is not None and art.origin_ruin_id == rdid:
                            w.artifacts.pop(aid, None)
                            civ.artifact_ids.remove(aid)

    # 5. Cultural diversity (enrich or streamline secondary cultural traditions)
    if gen_config.cultural_diversity > 1.25:
        extra_traditions = (
            "Starlight Chronicle Nights",
            "Guild-Craft Jubilee",
            "Wayfarer Hospitality Accord",
            "Season of Painted Lanterns",
        )
        for idx, cul in enumerate(sorted(w.cultures.values(), key=lambda c: c.id)):
            t = extra_traditions[idx % len(extra_traditions)]
            if t not in cul.cultural_traditions:
                cul.cultural_traditions.append(t)

    return engine


# ---------------------------------------------------------------------------
# Step 12.2 — World Preview Payload
# ---------------------------------------------------------------------------

def build_world_preview(engine: SimulationEngine, gen_config: WorldGenerationConfig) -> dict[str, Any]:
    """Build a complete Year-0 World Preview JSON payload (map, biomes, settlements, civilizations, geo features)."""
    w = engine.world
    wm = w.world_map

    biome_counts: dict[str, int] = {}
    if wm is not None:
        for t in wm.tiles:
            if t.habitable:
                bv = t.biome.value
                biome_counts[bv] = biome_counts.get(bv, 0) + 1

    settlements_preview = [
        {
            "id": s.id,
            "name": s.name,
            "x": round(s.x, 1),
            "y": round(s.y, 1),
            "biome": s.biome.value,
            "race": s.race,
            "population": s.population,
            "urbanTier": s.urban_tier,
            "specialization": s.specialization,
            "factionId": s.faction_id,
            "dominantFaith": s.dominant_faith_id,
            "arcaneLevel": s.arcane_level,
        }
        for s in sorted(w.living_settlements(), key=lambda st: st.id)
    ]

    civilizations_preview = []
    for f in sorted(w.living_factions(), key=lambda fac: fac.id):
        prof = f.political_profile
        gov_form = prof.government_form.value if isinstance(prof, PoliticalProfile) else f.government_type
        primary_econ = prof.economy.primary_sector if isinstance(prof, PoliticalProfile) else "Mixed"
        civilizations_preview.append(
            {
                "id": f.id,
                "name": f.name,
                "tier": f.tier.value,
                "race": f.race,
                "rulingHouse": f.ruling_house,
                "governmentForm": gov_form,
                "primaryEconomy": primary_econ,
                "capitalSettlementId": f.capital_settlement_id,
            }
        )

    geo_features: dict[str, Any] = {
        "rivers": [],
        "lakes": [],
        "deltas": [],
        "watersheds": [],
        "aquifers": [],
        "canonPins": [],
    }
    if wm is not None:
        geo_features["rivers"] = [
            {"id": r.id, "name": r.name, "length": r.length, "source": list(r.source), "mouth": list(r.mouth)}
            for r in wm.rivers[:20]
        ]
        geo_features["lakes"] = [
            {"id": lk.id, "name": lk.name, "center": list(lk.center), "tileCount": len(lk.tiles)}
            for lk in wm.lakes[:20]
        ]
        geo_features["deltas"] = [
            {"id": dt.id, "name": dt.name, "mouth": list(dt.mouth), "fertilityBonus": dt.fertility_bonus}
            for dt in wm.deltas[:12]
        ]
        geo_features["watersheds"] = [
            {"id": ws.id, "name": ws.name, "tileCount": ws.tile_count}
            for ws in wm.watersheds[:12]
        ]
        geo_features["aquifers"] = [
            {"id": aq.id, "name": aq.name, "tileCount": len(aq.tiles)}
            for aq in wm.underground_waters[:12]
        ]
        geo_features["canonPins"] = [
            {"id": p.id, "name": p.name, "x": p.x, "y": p.y, "biome": p.biome}
            for p in wm.canon_pins
        ]

    return {
        "config": gen_config.to_dict(),
        "map": {
            "width": w.map_width,
            "height": w.map_height,
            "biomeGrid": wm.to_compact_dict() if wm is not None else None,
            "biomeCounts": biome_counts,
        },
        "settlements": settlements_preview,
        "civilizations": civilizations_preview,
        "geographicalFeatures": geo_features,
        "summaryCounts": {
            "settlements": len(settlements_preview),
            "civilizations": len(civilizations_preview),
            "cultures": len(w.cultures),
            "languages": len(w.languages),
            "religiousInstitutions": len(w.religious_institutions),
            "arcaneInstitutions": len(w.arcane_institutions),
            "ancientCivilizations": len(w.ancient_civilizations),
            "ancientSettlements": len(w.ancient_settlements),
            "ancientRuins": len(w.dungeons),
            "artifacts": len(w.artifacts),
            "leyLines": len(w.ley_lines),
        },
    }


# ---------------------------------------------------------------------------
# Step 12.4 — Six-Category Generation Validation Report
# ---------------------------------------------------------------------------

def validate_generated_world(engine: SimulationEngine) -> WorldQualityReport:
    """Run all 6 Phase 12.4 Quality Control checks on a generated Year-0 world."""
    w = engine.world
    issues: list[WorldQualityIssue] = []

    # 1. Canon Violations (skip fixed 60x60 geography pin check if scaled to COMPACT/LARGE)
    canon_reg = getattr(w, "canon_registry", None)
    if isinstance(canon_reg, CanonRegistry):
        vres = CanonValidator(canon_reg).validate_world_state(w)
        for viol in vres.violations:
            if (
                (w.map_width != 60 or w.map_height != 60)
                and viol.code in ("CANON_GEOGRAPHY_BIOME_VIOLATION", "CANON_GEOGRAPHY_LANDFORM_VIOLATION")
            ):
                continue
            issues.append(
                WorldQualityIssue(
                    category="canon_violations",
                    severity="ERROR",
                    code=viol.code,
                    entity_type="canon",
                    entity_id=str(viol.entity_id or "world"),
                    message=viol.message,
                )
            )
    rel_audit = validate_world_religions(w)
    for msg in rel_audit.get("issues", []):
        issues.append(
            WorldQualityIssue(
                category="canon_violations",
                severity="ERROR",
                code="RELIGION_CANON_VIOLATION",
                entity_type="religion",
                entity_id="world",
                message=msg,
            )
        )
    mag_audit = validate_world_magical_discoveries(w)
    for msg in mag_audit.get("issues", []):
        issues.append(
            WorldQualityIssue(
                category="canon_violations",
                severity="ERROR",
                code="MAGICAL_LAW_VIOLATION",
                entity_type="arcane",
                entity_id="world",
                message=msg,
            )
        )

    # 2. Invalid Geographical Placements
    for s in sorted(w.settlements.values(), key=lambda st: st.id):
        if not (0 <= s.x < w.map_width and 0 <= s.y < w.map_height):
            issues.append(
                WorldQualityIssue(
                    category="invalid_geographical_placements",
                    severity="ERROR",
                    code="SETTLEMENT_OUT_OF_BOUNDS",
                    entity_type="settlement",
                    entity_id=str(s.id),
                    message=f"Settlement '{s.name}' at ({s.x}, {s.y}) is outside map bounds {w.map_width}x{w.map_height}.",
                )
            )
        elif w.world_map is not None:
            tile = w.world_map.tile_at(s.x, s.y)
            if not tile.habitable:
                issues.append(
                    WorldQualityIssue(
                        category="invalid_geographical_placements",
                        severity="ERROR",
                        code="SETTLEMENT_ON_UNINHABITABLE_TILE",
                        entity_type="settlement",
                        entity_id=str(s.id),
                        message=f"Settlement '{s.name}' is placed on uninhabitable ocean/border tile ({int(s.x)}, {int(s.y)}).",
                    )
                )

    # 3. Broken Relationships
    for s in sorted(w.settlements.values(), key=lambda st: st.id):
        if s.faction_id not in w.factions:
            issues.append(
                WorldQualityIssue(
                    category="broken_relationships",
                    severity="ERROR",
                    code="SETTLEMENT_MISSING_FACTION",
                    entity_type="settlement",
                    entity_id=str(s.id),
                    message=f"Settlement '{s.name}' references missing faction_id={s.faction_id}.",
                )
            )
        if s.ruler_id is not None and s.ruler_id not in w.characters:
            issues.append(
                WorldQualityIssue(
                    category="broken_relationships",
                    severity="ERROR",
                    code="SETTLEMENT_MISSING_RULER",
                    entity_type="settlement",
                    entity_id=str(s.id),
                    message=f"Settlement '{s.name}' references missing ruler_id={s.ruler_id}.",
                )
            )
    for c in sorted(w.characters.values(), key=lambda ch: ch.id):
        if c.parent_id is not None and c.parent_id not in w.characters:
            issues.append(
                WorldQualityIssue(
                    category="broken_relationships",
                    severity="ERROR",
                    code="CHARACTER_MISSING_PARENT",
                    entity_type="character",
                    entity_id=str(c.id),
                    message=f"Character '{c.name}' references missing parent_id={c.parent_id}.",
                )
            )
        if c.spouse_id is not None and c.spouse_id not in w.characters:
            issues.append(
                WorldQualityIssue(
                    category="broken_relationships",
                    severity="ERROR",
                    code="CHARACTER_MISSING_SPOUSE",
                    entity_type="character",
                    entity_id=str(c.id),
                    message=f"Character '{c.name}' references missing spouse_id={c.spouse_id}.",
                )
            )

    # 4. Missing Dependencies
    for s in sorted(w.living_settlements(), key=lambda st: st.id):
        if not s.culture_id or s.culture_id not in w.cultures:
            issues.append(
                WorldQualityIssue(
                    category="missing_dependencies",
                    severity="ERROR",
                    code="SETTLEMENT_MISSING_CULTURE",
                    entity_type="settlement",
                    entity_id=str(s.id),
                    message=f"Living settlement '{s.name}' lacks a valid Culture dependency.",
                )
            )
        if not s.is_apocalyptic_cult and (not s.dominant_faith_id or s.dominant_faith_id not in w.pantheon):
            issues.append(
                WorldQualityIssue(
                    category="missing_dependencies",
                    severity="ERROR",
                    code="SETTLEMENT_MISSING_FAITH",
                    entity_type="settlement",
                    entity_id=str(s.id),
                    message=f"Living settlement '{s.name}' lacks a valid Pantheon faith dependency.",
                )
            )
    for f in sorted(w.living_factions(), key=lambda fac: fac.id):
        if not isinstance(f.political_profile, PoliticalProfile):
            issues.append(
                WorldQualityIssue(
                    category="missing_dependencies",
                    severity="ERROR",
                    code="FACTION_MISSING_POLITICAL_PROFILE",
                    entity_type="faction",
                    entity_id=str(f.id),
                    message=f"Living faction '{f.name}' is missing its Phase 8 PoliticalProfile.",
                )
            )

    # 5. Duplicate Entities
    seen_settlement_names: set[str] = set()
    for s in sorted(w.settlements.values(), key=lambda st: st.id):
        key = s.name.strip().lower()
        if key in seen_settlement_names:
            issues.append(
                WorldQualityIssue(
                    category="duplicate_entities",
                    severity="ERROR",
                    code="DUPLICATE_SETTLEMENT_NAME",
                    entity_type="settlement",
                    entity_id=str(s.id),
                    message=f"Duplicate settlement name '{s.name}' detected.",
                )
            )
        seen_settlement_names.add(key)

    seen_artifact_names: set[str] = set()
    for art in sorted(w.artifacts.values(), key=lambda a: a.id):
        key = art.name.strip().lower()
        if key in seen_artifact_names:
            issues.append(
                WorldQualityIssue(
                    category="duplicate_entities",
                    severity="ERROR",
                    code="DUPLICATE_ARTIFACT_NAME",
                    entity_type="artifact",
                    entity_id=str(art.id),
                    message=f"Duplicate unique artifact name '{art.name}' detected.",
                )
            )
        seen_artifact_names.add(key)

    # 6. Invalid Historical References
    prov_audit = validate_ancient_provenance(w)
    for msg in prov_audit.get("issues", []):
        issues.append(
            WorldQualityIssue(
                category="invalid_historical_references",
                severity="ERROR",
                code="ANCIENT_PROVENANCE_INVALID",
                entity_type="ancient_history",
                entity_id="world",
                message=msg,
            )
        )
    hc_report = HistoricalConsistencyValidator.validate_timeline(w, engine.events)
    for h_iss in hc_report.issues:
        issues.append(
            WorldQualityIssue(
                category="invalid_historical_references",
                severity=h_iss.severity,
                code=h_iss.code,
                entity_type=h_iss.entity_type,
                entity_id=h_iss.entity_id,
                message=h_iss.message,
            )
        )

    counts = {cat: 0 for cat in ALL_QUALITY_CATEGORIES}
    err_cnt = 0
    warn_cnt = 0
    for iss in issues:
        counts[iss.category] = counts.get(iss.category, 0) + 1
        if iss.severity == "ERROR":
            err_cnt += 1
        else:
            warn_cnt += 1

    return WorldQualityReport(
        valid=(err_cnt == 0),
        error_count=err_cnt,
        warning_count=warn_cnt,
        issues=issues,
        category_counts=counts,
    )


# ---------------------------------------------------------------------------
# Step 12.5 — Preview + Validate + Save Initial World State
# ---------------------------------------------------------------------------

def generate_preview_and_validate(
    gen_config: WorldGenerationConfig,
) -> tuple[SimulationEngine, dict[str, Any], WorldQualityReport]:
    """Generate a configured Year-0 world, assemble its Preview, and run 6-category Quality Control."""
    engine = build_configured_engine(gen_config)
    preview = build_world_preview(engine, gen_config)
    report = validate_generated_world(engine)
    return engine, preview, report


def save_validated_world(
    store: SessionStore,
    engine: SimulationEngine,
    gen_config: WorldGenerationConfig,
    *,
    name: str | None = None,
    world_id: str | None = None,
) -> dict[str, Any]:
    """Validate and persist a generated Year-0 world into SessionStore (strict gate: blocks if errors > 0)."""
    report = validate_generated_world(engine)
    if not report.valid:
        raise ValueError(
            f"Generated world failed Quality Control ({report.error_count} errors): "
            + "; ".join(i.message for i in report.issues[:5])
        )
    preview = build_world_preview(engine, gen_config)
    wid = world_id or f"world_{uuid.uuid4().hex[:10]}"
    label = (name or f"World Seed {gen_config.world_seed} ({gen_config.world_size.value})").strip()
    state_blob = serialize_engine_state(engine.export_state())
    return store.save_generated_world(
        world_id=wid,
        name=label,
        seed=gen_config.world_seed,
        config_dict=gen_config.to_dict(),
        preview_dict=preview,
        validation_dict=report.to_dict(),
        state_blob=state_blob,
    )
