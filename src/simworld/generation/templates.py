"""Composable Generation Templates and context-sensitive Weighted Rules (Step 2.5)."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

MutatorFn = Callable[[dict[str, Any], random.Random, dict[str, Any]], dict[str, Any]]


def _context_matches(context_facts: dict[str, Any], key: str, expected: tuple[str, ...]) -> bool:
    if key not in context_facts:
        return False
    val = context_facts[key]
    expected_lower = {e.lower() for e in expected}
    if isinstance(val, (list, tuple, set, frozenset)):
        return any(str(item).lower() in expected_lower for item in val)
    return str(val).lower() in expected_lower


@dataclass(slots=True)
class WeightModifier:
    """Context-driven multiplier/bonus applied when a context key matches any target value."""

    context_key: str
    match_values: tuple[str, ...]
    multiplier: float = 1.0
    bonus: float = 0.0

    def applies(self, context_facts: dict[str, Any]) -> bool:
        return _context_matches(context_facts, self.context_key, self.match_values)

    def to_dict(self) -> dict[str, Any]:
        return {
            "context_key": self.context_key,
            "match_values": list(self.match_values),
            "multiplier": self.multiplier,
            "bonus": self.bonus,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WeightModifier:
        raw_vals = data.get("match_values", ())
        if isinstance(raw_vals, str):
            raw_vals = (raw_vals,)
        return cls(
            context_key=str(data["context_key"]),
            match_values=tuple(str(v) for v in raw_vals),
            multiplier=float(data.get("multiplier", 1.0)),
            bonus=float(data.get("bonus", 0.0)),
        )


@dataclass(slots=True)
class WeightedOption:
    """Single candidate choice inside a WeightedSlot with hard filters and dynamic weights."""

    value: Any
    base_weight: float = 1.0
    required_context: dict[str, tuple[str, ...]] = field(default_factory=dict)
    forbidden_context: dict[str, tuple[str, ...]] = field(default_factory=dict)
    modifiers: tuple[WeightModifier, ...] = ()
    tags: tuple[str, ...] = ()

    def effective_weight(self, context_facts: dict[str, Any]) -> float:
        """Compute context-adjusted weight (returns 0.0 if excluded by context filters)."""
        for req_k, req_vals in self.required_context.items():
            if not _context_matches(context_facts, req_k, req_vals):
                return 0.0
        for forb_k, forb_vals in self.forbidden_context.items():
            if _context_matches(context_facts, forb_k, forb_vals):
                return 0.0

        weight = self.base_weight
        bonus = 0.0
        for mod in self.modifiers:
            if mod.applies(context_facts):
                weight *= mod.multiplier
                bonus += mod.bonus
        return max(0.0, round(weight + bonus, 6))

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": self.value,
            "base_weight": self.base_weight,
            "required_context": {k: list(v) for k, v in self.required_context.items()},
            "forbidden_context": {k: list(v) for k, v in self.forbidden_context.items()},
            "modifiers": [m.to_dict() for m in self.modifiers],
            "tags": list(self.tags),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WeightedOption:
        req = {
            str(k): (tuple([str(v)]) if isinstance(v, str) else tuple(str(x) for x in v))
            for k, v in data.get("required_context", {}).items()
        }
        forb = {
            str(k): (tuple([str(v)]) if isinstance(v, str) else tuple(str(x) for x in v))
            for k, v in data.get("forbidden_context", {}).items()
        }
        mods = tuple(WeightModifier.from_dict(m) for m in data.get("modifiers", ()))
        return cls(
            value=data["value"],
            base_weight=float(data.get("base_weight", 1.0)),
            required_context=req,
            forbidden_context=forb,
            modifiers=mods,
            tags=tuple(str(t) for t in data.get("tags", ())),
        )


@dataclass(slots=True)
class WeightedSlot:
    """Named template attribute resolved by weighted random selection over WeightedOptions."""

    name: str
    options: tuple[WeightedOption, ...]
    pick_count: int = 1
    unique: bool = True
    fallback: Any = None

    def resolve(self, rng: random.Random, context_facts: dict[str, Any]) -> Any:
        scored: list[tuple[WeightedOption, float]] = []
        for opt in self.options:
            w = opt.effective_weight(context_facts)
            if w > 0.0:
                scored.append((opt, w))

        if not scored:
            if self.pick_count == 1:
                return self.fallback
            return [self.fallback] if self.fallback is not None else []

        if self.pick_count <= 1:
            return _weighted_pick(rng, scored).value

        picks: list[Any] = []
        pool = list(scored)
        for _ in range(self.pick_count):
            if not pool:
                break
            chosen = _weighted_pick(rng, pool)
            picks.append(chosen.value)
            if self.unique:
                pool = [(opt, w) for opt, w in pool if opt.value != chosen.value]
        return picks

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "options": [o.to_dict() for o in self.options],
            "pick_count": self.pick_count,
            "unique": self.unique,
            "fallback": self.fallback,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WeightedSlot:
        return cls(
            name=str(data["name"]),
            options=tuple(WeightedOption.from_dict(o) for o in data.get("options", ())),
            pick_count=int(data.get("pick_count", 1)),
            unique=bool(data.get("unique", True)),
            fallback=data.get("fallback"),
        )


@dataclass(slots=True)
class NumericRangeRule:
    """Continuous or integer numeric variation rule with optional context shifts."""

    name: str
    min_value: float
    max_value: float
    is_int: bool = False
    context_shifts: tuple[WeightModifier, ...] = ()

    def resolve(self, rng: random.Random, context_facts: dict[str, Any]) -> int | float:
        lo = self.min_value
        hi = self.max_value
        mult = 1.0
        bonus = 0.0
        for shift in self.context_shifts:
            if shift.applies(context_facts):
                mult *= shift.multiplier
                bonus += shift.bonus
        raw = rng.uniform(lo, hi) * mult + bonus
        if self.is_int:
            return int(round(raw))
        return round(raw, 4)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "min_value": self.min_value,
            "max_value": self.max_value,
            "is_int": self.is_int,
            "context_shifts": [s.to_dict() for s in self.context_shifts],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NumericRangeRule:
        return cls(
            name=str(data["name"]),
            min_value=float(data["min_value"]),
            max_value=float(data["max_value"]),
            is_int=bool(data.get("is_int", False)),
            context_shifts=tuple(WeightModifier.from_dict(s) for s in data.get("context_shifts", ())),
        )


def _weighted_pick(rng: random.Random, scored: list[tuple[WeightedOption, float]]) -> WeightedOption:
    total = sum(w for _, w in scored)
    target = rng.uniform(0.0, total)
    acc = 0.0
    for opt, w in scored:
        acc += w
        if target <= acc:
            return opt
    return scored[-1][0]


@dataclass
class GenerationTemplate:
    """Flexible, context-driven procedural template (a guide, never a rigid static clone)."""

    id: str
    domain: str
    name: str
    version: str = "1.0.0"
    description: str = ""
    slots: dict[str, WeightedSlot] = field(default_factory=dict)
    ranges: dict[str, NumericRangeRule] = field(default_factory=dict)
    defaults: dict[str, Any] = field(default_factory=dict)
    tags: tuple[str, ...] = ()
    canon_refs: tuple[str, ...] = ()

    def evaluate(
        self,
        rng: random.Random,
        context_facts: dict[str, Any] | None = None,
        *,
        mutators: list[MutatorFn] | None = None,
        overrides: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Resolve all slots and ranges deterministically in sorted order, then apply variation hooks."""
        facts = dict(context_facts or {})
        out: dict[str, Any] = dict(self.defaults)

        for slot_name in sorted(self.slots.keys()):
            out[slot_name] = self.slots[slot_name].resolve(rng, facts)

        for range_name in sorted(self.ranges.keys()):
            out[range_name] = self.ranges[range_name].resolve(rng, facts)

        if mutators:
            for fn in mutators:
                out = fn(out, rng, facts)

        if overrides:
            out.update(overrides)

        out["_template_id"] = self.id
        out["_template_version"] = self.version
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "domain": self.domain,
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "slots": [self.slots[k].to_dict() for k in sorted(self.slots.keys())],
            "ranges": [self.ranges[k].to_dict() for k in sorted(self.ranges.keys())],
            "defaults": dict(self.defaults),
            "tags": list(self.tags),
            "canon_refs": list(self.canon_refs),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GenerationTemplate:
        slots_dict: dict[str, WeightedSlot] = {}
        for raw_slot in data.get("slots", []):
            slot = WeightedSlot.from_dict(raw_slot)
            slots_dict[slot.name] = slot
        ranges_dict: dict[str, NumericRangeRule] = {}
        for raw_range in data.get("ranges", []):
            rr = NumericRangeRule.from_dict(raw_range)
            ranges_dict[rr.name] = rr
        return cls(
            id=str(data["id"]),
            domain=str(data["domain"]),
            name=str(data["name"]),
            version=str(data.get("version", "1.0.0")),
            description=str(data.get("description", "")),
            slots=slots_dict,
            ranges=ranges_dict,
            defaults=dict(data.get("defaults", {})),
            tags=tuple(str(t) for t in data.get("tags", ())),
            canon_refs=tuple(str(c) for c in data.get("canon_refs", ())),
        )


class TemplateRegistry:
    """Registry storing composable GenerationTemplates across all worldgen domains."""

    def __init__(self) -> None:
        self._templates: dict[str, GenerationTemplate] = {}

    def register(self, template: GenerationTemplate, *, replace: bool = True) -> GenerationTemplate:
        if template.id in self._templates and not replace:
            raise ValueError(f"Template '{template.id}' is already registered.")
        self._templates[template.id] = template
        return template

    def get(self, template_id: str) -> GenerationTemplate | None:
        return self._templates.get(template_id)

    def list_templates(self, domain: str | None = None) -> list[GenerationTemplate]:
        items = [self._templates[k] for k in sorted(self._templates.keys())]
        if domain is not None:
            items = [t for t in items if t.domain == domain]
        return items

    def load_from_json(self, path: str | Path, *, replace: bool = True) -> list[GenerationTemplate]:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        raw_list = payload.get("templates", [payload] if "id" in payload else [])
        loaded: list[GenerationTemplate] = []
        for entry in raw_list:
            tmpl = GenerationTemplate.from_dict(entry)
            self.register(tmpl, replace=replace)
            loaded.append(tmpl)
        return loaded


def build_default_template_registry() -> TemplateRegistry:
    """Build starter GenerationTemplates demonstrating context-aware weighted rules across core domains."""
    reg = TemplateRegistry()

    # 1. Settlement founding template (biome + race aware)
    reg.register(
        GenerationTemplate(
            id="settlement:enclave_profile",
            domain="settlements",
            name="Founding Settlement Profile",
            version="1.0.0",
            description="Context-weighted civic character, economic focus, and fortification bias for new settlements.",
            slots={
                "civic_focus": WeightedSlot(
                    name="civic_focus",
                    options=(
                        WeightedOption(
                            value="Maritime Trade Hub",
                            base_weight=1.0,
                            required_context={"biome": ("COASTAL",)},
                            modifiers=(WeightModifier("race", ("Human", "Halfling", "Half-Elf"), multiplier=2.2),),
                        ),
                        WeightedOption(
                            value="Deep Forge Bastion",
                            base_weight=1.2,
                            modifiers=(
                                WeightModifier("biome", ("UNDERGROUND", "VOLCANIC"), multiplier=3.0),
                                WeightModifier("race", ("Dwarf", "Dragonborn"), multiplier=2.0),
                            ),
                        ),
                        WeightedOption(
                            value="Sylvan Sanctuary",
                            base_weight=1.0,
                            modifiers=(
                                WeightModifier("biome", ("FOREST",), multiplier=3.5),
                                WeightModifier("race", ("Elf",), multiplier=2.5),
                            ),
                        ),
                        WeightedOption(
                            value="Agrarian Breadbasket",
                            base_weight=1.4,
                            modifiers=(WeightModifier("biome", ("PLAINS", "COASTAL"), multiplier=2.0),),
                        ),
                        WeightedOption(
                            value="Frontier Watchpost",
                            base_weight=1.0,
                            modifiers=(
                                WeightModifier("biome", ("TUNDRA", "VOLCANIC"), multiplier=2.2),
                                WeightModifier("is_danger_zone", ("True",), multiplier=2.5),
                            ),
                        ),
                    ),
                    fallback="Frontier Watchpost",
                ),
                "architectural_accent": WeightedSlot(
                    name="architectural_accent",
                    options=(
                        WeightedOption("Sea-Stone Terraces", 1.0, required_context={"biome": ("COASTAL",)}),
                        WeightedOption("Living Timber Spires", 1.0, modifiers=(WeightModifier("biome", ("FOREST",), 3.0),)),
                        WeightedOption("Obsidian Bastions", 1.0, modifiers=(WeightModifier("biome", ("VOLCANIC", "UNDERGROUND"), 3.0),)),
                        WeightedOption("White-Stone Keeps", 1.5, modifiers=(WeightModifier("biome", ("PLAINS",), 2.0),)),
                        WeightedOption("Hearth-Timber Longhalls", 1.0, modifiers=(WeightModifier("biome", ("TUNDRA",), 3.5),)),
                    ),
                    fallback="Timber & Stone",
                ),
            },
            ranges={
                "initial_prosperity": NumericRangeRule(
                    name="initial_prosperity",
                    min_value=0.85,
                    max_value=1.15,
                    context_shifts=(
                        WeightModifier("biome", ("COASTAL", "PLAINS"), bonus=0.10),
                        WeightModifier("is_danger_zone", ("True",), bonus=-0.08),
                    ),
                )
            },
            tags=("settlement", "starter"),
        )
    )

    # 2. Culture seed template (biome + race aware)
    reg.register(
        GenerationTemplate(
            id="culture:founding_ethos",
            domain="cultures",
            name="Founding Culture Ethos Guide",
            version="1.0.0",
            description="Weighted social values and legal tendencies shaped by environment and founding race.",
            slots={
                "primary_value": WeightedSlot(
                    name="primary_value",
                    options=(
                        WeightedOption("Mercantile", 1.2, modifiers=(WeightModifier("biome", ("COASTAL",), 2.5),)),
                        WeightedOption("Scholarly", 1.2, modifiers=(WeightModifier("race", ("Elf", "Human"), 2.0),)),
                        WeightedOption("Martial", 1.2, modifiers=(WeightModifier("biome", ("VOLCANIC", "TUNDRA"), 2.5),)),
                        WeightedOption("Mystic", 1.1, modifiers=(WeightModifier("biome", ("FOREST",), 2.5),)),
                        WeightedOption("Traditionalist", 1.2, modifiers=(WeightModifier("biome", ("UNDERGROUND",), 2.5),)),
                        WeightedOption("Hospitality", 1.1, modifiers=(WeightModifier("race", ("Halfling",), 2.5),)),
                    ),
                    fallback="Traditionalist",
                ),
            },
            tags=("culture", "starter"),
        )
    )

    # 3. Artifact motif template
    reg.register(
        GenerationTemplate(
            id="artifact:forging_motif",
            domain="artifacts",
            name="Artifact Forging Motif",
            version="1.0.0",
            description="Weighted material and aesthetic motifs for newly forged legendary artifacts.",
            slots={
                "material": WeightedSlot(
                    name="material",
                    options=(
                        WeightedOption("Star-Forged Mithril", 1.2, modifiers=(WeightModifier("race", ("Elf", "Dwarf"), 2.2),)),
                        WeightedOption("Volcanic Obsidian-Steel", 1.0, modifiers=(WeightModifier("biome", ("VOLCANIC",), 3.0),)),
                        WeightedOption("Sun-Gilded Orichalcum", 1.2, modifiers=(WeightModifier("race", ("Human", "Dragonborn"), 2.0),)),
                        WeightedOption("Heartwood & Amber", 1.0, modifiers=(WeightModifier("biome", ("FOREST",), 3.0),)),
                        WeightedOption("Abyssal Cold-Iron", 0.6, required_context={"is_cursed": ("True",)}),
                    ),
                    fallback="Tempered Steel",
                ),
            },
            tags=("artifact", "starter"),
        )
    )

    return reg
