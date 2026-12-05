"""Canon Registry, Canon Constraints, Canon Validator, and Historical Anchors (Phase 1).

Protects established lore (deities, canonical races, continents, ancient civilizations,
historical events/anchors, magical laws, and unique artifacts) from being overwritten or
contradicted by procedural world generators while permitting rich emergent history.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any


class CanonEntityType(str, Enum):
    """Supported canonical lore entity categories."""

    DEITY = "DEITY"
    RACE = "RACE"
    CONTINENT = "CONTINENT"
    ANCIENT_CIVILIZATION = "ANCIENT_CIVILIZATION"
    HISTORICAL_EVENT = "HISTORICAL_EVENT"
    MAGICAL_LAW = "MAGICAL_LAW"
    UNIQUE_ARTIFACT = "UNIQUE_ARTIFACT"
    GEOGRAPHIC_FEATURE = "GEOGRAPHIC_FEATURE"
    SPECIES = "SPECIES"


class EnforcementMode(str, Enum):
    """How CanonValidator reacts when a canon violation is detected."""

    REJECT = "REJECT"  # Return ValidationResult(valid=False); generator skips/falls back safely.
    STRICT = "STRICT"  # Raise CanonViolationError immediately.
    LOG_ONLY = "LOG_ONLY"  # Record violation for auditing without blocking execution.


class AnchorMode(str, Enum):
    """Runtime behavior of a protected HistoricalAnchor."""

    PRE_TIMELINE = "PRE_TIMELINE"  # Established fact prior to Year 0 (worldgen/ancients respect it).
    YEAR_ZERO = "YEAR_ZERO"  # Year-0/Year-1 bootstrap fact linked to initial arrival.
    TIMELINE_EVENT = "TIMELINE_EVENT"  # Emitted as a canonical EventLog on its target year (>= 1).


class CanonViolationError(ValueError):
    """Raised in STRICT mode or on illegal registry overwrite of an immutable canon record."""

    def __init__(self, message: str, violations: list[CanonViolation] | None = None) -> None:
        super().__init__(message)
        self.violations: list[CanonViolation] = list(violations or [])


@dataclass(slots=True)
class CanonEntity:
    """Representation of an established canonical lore entity."""

    id: str
    entity_type: CanonEntityType
    name: str
    immutable: bool = True
    summary: str = ""
    immutable_fields: tuple[str, ...] = ()
    attributes: dict[str, Any] = field(default_factory=dict)
    tags: tuple[str, ...] = ()
    era: str | None = None
    source: str = "canon_default"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "entity_type": self.entity_type.value,
            "name": self.name,
            "immutable": self.immutable,
            "summary": self.summary,
            "immutable_fields": list(self.immutable_fields),
            "attributes": dict(self.attributes),
            "tags": list(self.tags),
            "era": self.era,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], *, default_source: str = "custom") -> CanonEntity:
        raw_type = data["entity_type"]
        etype = raw_type if isinstance(raw_type, CanonEntityType) else CanonEntityType(str(raw_type))
        return cls(
            id=str(data["id"]),
            entity_type=etype,
            name=str(data["name"]),
            immutable=bool(data.get("immutable", True)),
            summary=str(data.get("summary", "")),
            immutable_fields=tuple(str(f) for f in data.get("immutable_fields", ())),
            attributes=dict(data.get("attributes", {})),
            tags=tuple(str(t) for t in data.get("tags", ())),
            era=str(data["era"]) if data.get("era") is not None else None,
            source=str(data.get("source", default_source)),
        )


@dataclass(slots=True)
class HistoricalAnchor:
    """An immutable historical milestone that procedural history must respect."""

    id: str
    name: str
    year: int
    end_year: int | None = None
    era: str = "Age of Arrival"
    anchor_mode: AnchorMode = AnchorMode.TIMELINE_EVENT
    event_type: str = "HISTORICAL_ANCHOR"
    impact_score: int = 9
    summary: str = ""
    immutable_facts: dict[str, Any] = field(default_factory=dict)
    locked_entity_ids: tuple[str, ...] = ()
    allow_procedural_context: bool = True
    triggered: bool = False
    triggered_event_id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "year": self.year,
            "end_year": self.end_year,
            "era": self.era,
            "anchor_mode": self.anchor_mode.value,
            "event_type": self.event_type,
            "impact_score": self.impact_score,
            "summary": self.summary,
            "immutable_facts": dict(self.immutable_facts),
            "locked_entity_ids": list(self.locked_entity_ids),
            "allow_procedural_context": self.allow_procedural_context,
            "triggered": self.triggered,
            "triggered_event_id": self.triggered_event_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HistoricalAnchor:
        raw_mode = data.get("anchor_mode", AnchorMode.TIMELINE_EVENT.value)
        mode = raw_mode if isinstance(raw_mode, AnchorMode) else AnchorMode(str(raw_mode))
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            year=int(data["year"]),
            end_year=int(data["end_year"]) if data.get("end_year") is not None else None,
            era=str(data.get("era", "Age of Arrival")),
            anchor_mode=mode,
            event_type=str(data.get("event_type", "HISTORICAL_ANCHOR")),
            impact_score=max(1, min(10, int(data.get("impact_score", 9)))),
            summary=str(data.get("summary", "")),
            immutable_facts=dict(data.get("immutable_facts", {})),
            locked_entity_ids=tuple(str(eid) for eid in data.get("locked_entity_ids", ())),
            allow_procedural_context=bool(data.get("allow_procedural_context", True)),
            triggered=bool(data.get("triggered", False)),
            triggered_event_id=(
                int(data["triggered_event_id"]) if data.get("triggered_event_id") is not None else None
            ),
        )


@dataclass(slots=True)
class CanonConstraints:
    """Rules defining what procedural generators are permitted or forbidden to do."""

    allow_new_deities: bool = False
    allow_forgotten_domain_ascension: bool = True
    allow_new_races: bool = False
    allow_emergent_canonical_races: bool = True
    allow_modify_immutable_entities: bool = False
    allow_duplicate_unique_artifacts: bool = False
    allow_alter_historical_anchors: bool = False
    allow_break_magical_laws: bool = False
    max_legendary_artifacts: int = 18
    enforcement_mode: EnforcementMode = EnforcementMode.REJECT
    custom_rules: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "allow_new_deities": self.allow_new_deities,
            "allow_forgotten_domain_ascension": self.allow_forgotten_domain_ascension,
            "allow_new_races": self.allow_new_races,
            "allow_emergent_canonical_races": self.allow_emergent_canonical_races,
            "allow_modify_immutable_entities": self.allow_modify_immutable_entities,
            "allow_duplicate_unique_artifacts": self.allow_duplicate_unique_artifacts,
            "allow_alter_historical_anchors": self.allow_alter_historical_anchors,
            "allow_break_magical_laws": self.allow_break_magical_laws,
            "max_legendary_artifacts": self.max_legendary_artifacts,
            "enforcement_mode": self.enforcement_mode.value,
            "custom_rules": dict(self.custom_rules),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CanonConstraints:
        raw_mode = data.get("enforcement_mode", EnforcementMode.REJECT.value)
        mode = raw_mode if isinstance(raw_mode, EnforcementMode) else EnforcementMode(str(raw_mode))
        return cls(
            allow_new_deities=bool(data.get("allow_new_deities", False)),
            allow_forgotten_domain_ascension=bool(data.get("allow_forgotten_domain_ascension", True)),
            allow_new_races=bool(data.get("allow_new_races", False)),
            allow_emergent_canonical_races=bool(data.get("allow_emergent_canonical_races", True)),
            allow_modify_immutable_entities=bool(data.get("allow_modify_immutable_entities", False)),
            allow_duplicate_unique_artifacts=bool(data.get("allow_duplicate_unique_artifacts", False)),
            allow_alter_historical_anchors=bool(data.get("allow_alter_historical_anchors", False)),
            allow_break_magical_laws=bool(data.get("allow_break_magical_laws", False)),
            max_legendary_artifacts=int(data.get("max_legendary_artifacts", 18)),
            enforcement_mode=mode,
            custom_rules=dict(data.get("custom_rules", {})),
        )


@dataclass(slots=True)
class CanonViolation:
    """Single detected conflict between generated content and canonical lore."""

    code: str
    message: str
    severity: str = "ERROR"  # ERROR or WARNING
    entity_id: str | None = None
    constraint: str | None = None
    field_name: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "severity": self.severity,
            "entity_id": self.entity_id,
            "constraint": self.constraint,
            "field_name": self.field_name,
            "details": dict(self.details),
        }


@dataclass(slots=True)
class ValidationResult:
    """Outcome of a CanonValidator check."""

    valid: bool
    violations: list[CanonViolation] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def summary(self) -> str:
        if self.valid:
            return "OK"
        return "; ".join(v.message for v in self.violations)


@dataclass
class CanonRegistry:
    """Central registry for canonical entities, generator constraints, and historical anchors."""

    entities: dict[str, CanonEntity] = field(default_factory=dict)
    anchors: dict[str, HistoricalAnchor] = field(default_factory=dict)
    constraints: CanonConstraints = field(default_factory=CanonConstraints)
    checks_passed: int = 0
    violations_blocked: int = 0
    violation_log: list[dict[str, Any]] = field(default_factory=list)

    def register_entity(self, entity: CanonEntity, *, allow_override: bool = False) -> CanonEntity:
        """Register a canonical entity; blocks overwriting an existing immutable entity unless allow_override=True."""
        existing = self.entities.get(entity.id)
        if existing is not None and existing.immutable and not allow_override:
            raise CanonViolationError(
                f"Cannot overwrite immutable canon entity '{entity.id}' ({existing.name}).",
                violations=[
                    CanonViolation(
                        code="IMMUTABLE_ENTITY_OVERWRITE",
                        message=f"Canon entity '{entity.id}' is immutable and cannot be overwritten.",
                        entity_id=entity.id,
                        constraint="allow_modify_immutable_entities",
                    )
                ],
            )
        self.entities[entity.id] = entity
        return entity

    def register_anchor(self, anchor: HistoricalAnchor, *, allow_override: bool = False) -> HistoricalAnchor:
        """Register a protected HistoricalAnchor."""
        existing = self.anchors.get(anchor.id)
        if existing is not None and not allow_override and not self.constraints.allow_alter_historical_anchors:
            raise CanonViolationError(
                f"Cannot overwrite protected historical anchor '{anchor.id}' ({existing.name}).",
                violations=[
                    CanonViolation(
                        code="HISTORICAL_ANCHOR_IMMUTABLE",
                        message=f"Historical anchor '{anchor.id}' cannot be overwritten.",
                        entity_id=anchor.id,
                        constraint="allow_alter_historical_anchors",
                    )
                ],
            )
        self.anchors[anchor.id] = anchor
        return anchor

    def get_entity(self, entity_id: str) -> CanonEntity | None:
        return self.entities.get(entity_id)

    def list_entities(self, entity_type: CanonEntityType | None = None) -> list[CanonEntity]:
        if entity_type is None:
            return [self.entities[k] for k in sorted(self.entities.keys())]
        return [
            self.entities[k]
            for k in sorted(self.entities.keys())
            if self.entities[k].entity_type == entity_type
        ]

    def find_entity_by_name(
        self,
        name: str,
        entity_type: CanonEntityType | None = None,
    ) -> CanonEntity | None:
        needle = name.strip().lower()
        for key in sorted(self.entities.keys()):
            ent = self.entities[key]
            if entity_type is not None and ent.entity_type != entity_type:
                continue
            if ent.name.strip().lower() == needle:
                return ent
        return None

    def get_anchor(self, anchor_id: str) -> HistoricalAnchor | None:
        return self.anchors.get(anchor_id)

    def list_anchors(self, mode: AnchorMode | None = None) -> list[HistoricalAnchor]:
        items = list(self.anchors.values())
        if mode is not None:
            items = [a for a in items if a.anchor_mode == mode]
        items.sort(key=lambda a: (a.year, a.id))
        return items

    def anchors_for_year(self, year: int, *, mode: AnchorMode | None = None) -> list[HistoricalAnchor]:
        return [
            a
            for a in self.list_anchors(mode=mode)
            if a.year == year
        ]

    def is_immutable(self, entity_id: str, field_name: str | None = None) -> bool:
        """Check whether an entity (or a specific field on that entity) is canonically immutable."""
        ent = self.entities.get(entity_id)
        if ent is None:
            anchor = self.anchors.get(entity_id)
            if anchor is not None:
                return not self.constraints.allow_alter_historical_anchors
            return False
        if not ent.immutable:
            return False
        if field_name is None:
            return True
        if not ent.immutable_fields:
            return True
        return field_name in ent.immutable_fields

    def check_constraint(self, constraint_name: str) -> Any:
        """Query a named constraint from CanonConstraints or custom_rules."""
        if hasattr(self.constraints, constraint_name):
            return getattr(self.constraints, constraint_name)
        if constraint_name in self.constraints.custom_rules:
            return self.constraints.custom_rules[constraint_name]
        raise KeyError(f"Unknown canon constraint: {constraint_name}")

    def canonical_deity_ids(self) -> set[str]:
        out: set[str] = set()
        for ent in self.entities.values():
            if ent.entity_type == CanonEntityType.DEITY:
                raw_id = ent.attributes.get("domain_id") or ent.id.removeprefix("deity:")
                out.add(str(raw_id))
        return out

    def canonical_race_ids(self) -> set[str]:
        out: set[str] = set()
        for ent in self.entities.values():
            if ent.entity_type == CanonEntityType.RACE:
                raw_id = ent.attributes.get("subrace_id") or ent.id.removeprefix("race:")
                out.add(str(raw_id))
        return out

    def detect_conflicts(
        self,
        entity_type: CanonEntityType,
        *,
        entity_id: str | None = None,
        name: str | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> list[CanonViolation]:
        """Detect conflicts between a candidate generated entity and registered canon."""
        conflicts: list[CanonViolation] = []
        attrs = attributes or {}

        if entity_id is not None and entity_id in self.entities:
            existing = self.entities[entity_id]
            if existing.immutable and not self.constraints.allow_modify_immutable_entities:
                conflicts.append(
                    CanonViolation(
                        code="CANON_ID_CONFLICT",
                        message=f"Generated {entity_type.value} collides with immutable canon entity '{entity_id}' ({existing.name}).",
                        entity_id=entity_id,
                        constraint="allow_modify_immutable_entities",
                    )
                )

        if name is not None:
            by_name = self.find_entity_by_name(name, entity_type=entity_type)
            if by_name is not None and by_name.id != entity_id:
                if entity_type == CanonEntityType.UNIQUE_ARTIFACT and not self.constraints.allow_duplicate_unique_artifacts:
                    conflicts.append(
                        CanonViolation(
                            code="DUPLICATE_UNIQUE_ARTIFACT",
                            message=f"Artifact name '{name}' conflicts with unique canonical artifact '{by_name.id}'.",
                            entity_id=by_name.id,
                            constraint="allow_duplicate_unique_artifacts",
                        )
                    )
                elif by_name.immutable and not self.constraints.allow_modify_immutable_entities:
                    conflicts.append(
                        CanonViolation(
                            code="CANON_NAME_CONFLICT",
                            message=f"Generated {entity_type.value} name '{name}' conflicts with canonical entity '{by_name.id}'.",
                            entity_id=by_name.id,
                            constraint="allow_modify_immutable_entities",
                        )
                    )

        if entity_type == CanonEntityType.DEITY:
            domain_id = str(attrs.get("domain_id") or (entity_id or "").removeprefix("deity:"))
            if domain_id and domain_id not in self.canonical_deity_ids() and not self.constraints.allow_new_deities:
                conflicts.append(
                    CanonViolation(
                        code="NEW_DEITY_FORBIDDEN",
                        message=f"Cannot create new deity '{name or domain_id}' ({domain_id}) while allow_new_deities=False.",
                        entity_id=entity_id or f"deity:{domain_id}",
                        constraint="allow_new_deities",
                    )
                )

        if entity_type == CanonEntityType.RACE:
            subrace_id = str(attrs.get("subrace_id") or (entity_id or "").removeprefix("race:"))
            if subrace_id and subrace_id not in self.canonical_race_ids() and not self.constraints.allow_new_races:
                conflicts.append(
                    CanonViolation(
                        code="NEW_RACE_FORBIDDEN",
                        message=f"Cannot introduce unregistered race '{name or subrace_id}' while allow_new_races=False.",
                        entity_id=entity_id or f"race:{subrace_id}",
                        constraint="allow_new_races",
                    )
                )

        return conflicts

    def record_audit(self, result: ValidationResult) -> None:
        if result.valid:
            self.checks_passed += 1
        else:
            self.violations_blocked += len(result.violations)
            for v in result.violations:
                if len(self.violation_log) < 200:
                    self.violation_log.append(v.to_dict())

    def merge_dict(self, payload: dict[str, Any], *, source: str = "custom", allow_override: bool = True) -> None:
        """Overlay constraints, entities, and historical anchors from a JSON dict."""
        if "constraints" in payload and isinstance(payload["constraints"], dict):
            merged = self.constraints.to_dict()
            merged.update(payload["constraints"])
            self.constraints = CanonConstraints.from_dict(merged)

        for raw_ent in payload.get("entities", []):
            ent = CanonEntity.from_dict(raw_ent, default_source=source)
            self.register_entity(ent, allow_override=allow_override)

        for raw_anchor in payload.get("historical_anchors", []):
            anchor = HistoricalAnchor.from_dict(raw_anchor)
            self.register_anchor(anchor, allow_override=allow_override)

    def to_dict(self) -> dict[str, Any]:
        return {
            "constraints": self.constraints.to_dict(),
            "entities": [e.to_dict() for e in self.list_entities()],
            "historical_anchors": [a.to_dict() for a in self.list_anchors()],
            "checks_passed": self.checks_passed,
            "violations_blocked": self.violations_blocked,
            "violation_log": list(self.violation_log),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CanonRegistry:
        reg = cls(
            constraints=CanonConstraints.from_dict(data.get("constraints", {})),
            checks_passed=int(data.get("checks_passed", 0)),
            violations_blocked=int(data.get("violations_blocked", 0)),
            violation_log=list(data.get("violation_log", [])),
        )
        for raw_ent in data.get("entities", []):
            reg.register_entity(CanonEntity.from_dict(raw_ent), allow_override=True)
        for raw_anchor in data.get("historical_anchors", []):
            reg.register_anchor(HistoricalAnchor.from_dict(raw_anchor), allow_override=True)
        return reg


class CanonValidator:
    """Validates procedural generation outputs against a CanonRegistry."""

    def __init__(self, registry: CanonRegistry) -> None:
        self.registry = registry

    def enforce(self, result: ValidationResult) -> ValidationResult:
        """Apply registry enforcement policy (REJECT / STRICT / LOG_ONLY) and record audit counters."""
        self.registry.record_audit(result)
        mode = self.registry.constraints.enforcement_mode
        if not result.valid:
            if mode == EnforcementMode.STRICT:
                raise CanonViolationError(result.summary, violations=result.violations)
            if mode == EnforcementMode.LOG_ONLY:
                return ValidationResult(
                    valid=True,
                    violations=result.violations,
                    warnings=[v.message for v in result.violations] + result.warnings,
                )
        return result

    def validate_new_deity(
        self,
        deity_id: str,
        name: str,
        domain: str,
        alignment: str = "NEUTRAL",
    ) -> ValidationResult:
        """Reject creating a new deity when allow_new_deities=False or on canonical conflict."""
        violations: list[CanonViolation] = []
        canon_ids = self.registry.canonical_deity_ids()
        norm_id = deity_id.removeprefix("deity:")

        if norm_id not in canon_ids and not self.registry.constraints.allow_new_deities:
            violations.append(
                CanonViolation(
                    code="NEW_DEITY_FORBIDDEN",
                    message=(
                        f"Generator attempted to create new deity '{name}' (id='{norm_id}', domain='{domain}'), "
                        f"which is rejected because allow_new_deities=False."
                    ),
                    entity_id=f"deity:{norm_id}",
                    constraint="allow_new_deities",
                    details={"deity_id": norm_id, "name": name, "domain": domain, "alignment": alignment},
                )
            )
        elif norm_id in canon_ids:
            existing = self.registry.get_entity(f"deity:{norm_id}")
            if existing is not None and existing.immutable and not self.registry.constraints.allow_modify_immutable_entities:
                violations.append(
                    CanonViolation(
                        code="DEITY_ALREADY_CANONICAL",
                        message=f"Deity '{norm_id}' ({existing.name}) is already registered as an immutable canon deity.",
                        entity_id=existing.id,
                        constraint="allow_modify_immutable_entities",
                    )
                )

        # Also check name collision against other canonical deities
        name_hit = self.registry.find_entity_by_name(name, entity_type=CanonEntityType.DEITY)
        if name_hit is not None and name_hit.id != f"deity:{norm_id}":
            violations.append(
                CanonViolation(
                    code="DEITY_NAME_CONFLICT",
                    message=f"Deity name '{name}' conflicts with established canon deity '{name_hit.id}'.",
                    entity_id=name_hit.id,
                    constraint="allow_modify_immutable_entities",
                )
            )

        return self.enforce(ValidationResult(valid=not violations, violations=violations))

    def validate_deity_mutation(
        self,
        deity_id: str,
        proposed_changes: dict[str, Any],
        *,
        current_rank: str | None = None,
        is_mortal_ascension: bool = False,
        current_deity_count: int | None = None,
    ) -> ValidationResult:
        """Enforce Soft-Guard immutability on canonical deities.

        - Runtime simulation fields (e.g., worshiper_count, divine_rank, schism_sects) are always allowed.
        - Protected identity fields (id, name, domain, alignment, orthodox_sect) are blocked for active deities.
        - Soft-Guard exception: mortal ascension onto a FORGOTTEN domain is permitted when
          `allow_forgotten_domain_ascension=True`, provided `domain` and `alignment` are unchanged and
          total deity count does not exceed the canonical pantheon size.
        """
        norm_id = deity_id.removeprefix("deity:")
        canonical_key = f"deity:{norm_id}"
        ent = self.registry.get_entity(canonical_key)
        if ent is None or not ent.immutable or self.registry.constraints.allow_modify_immutable_entities:
            return self.enforce(ValidationResult(valid=True))

        violations: list[CanonViolation] = []
        canon_count = len(self.registry.canonical_deity_ids())

        # Check Soft-Guard exception for FORGOTTEN domain ascension
        ascension_allowed = (
            is_mortal_ascension
            and current_rank == "FORGOTTEN"
            and self.registry.constraints.allow_forgotten_domain_ascension
            and (current_deity_count is None or current_deity_count <= canon_count)
        )

        if is_mortal_ascension and not ascension_allowed:
            if current_rank != "FORGOTTEN":
                violations.append(
                    CanonViolation(
                        code="ACTIVE_DEITY_ASCENSION_FORBIDDEN",
                        message=f"Cannot replace active canon deity '{ent.name}' ({norm_id}, rank={current_rank}).",
                        entity_id=canonical_key,
                        constraint="allow_modify_immutable_entities",
                    )
                )
            elif not self.registry.constraints.allow_forgotten_domain_ascension:
                violations.append(
                    CanonViolation(
                        code="FORGOTTEN_ASCENSION_FORBIDDEN",
                        message=(
                            f"Mortal ascension onto FORGOTTEN domain '{norm_id}' ({ent.name}) is rejected "
                            f"because allow_forgotten_domain_ascension=False."
                        ),
                        entity_id=canonical_key,
                        constraint="allow_forgotten_domain_ascension",
                    )
                )
            elif current_deity_count is not None and current_deity_count > canon_count:
                violations.append(
                    CanonViolation(
                        code="DEITY_COUNT_EXCEEDED",
                        message=f"Pantheon count ({current_deity_count}) exceeds canonical ceiling ({canon_count}).",
                        entity_id=canonical_key,
                        constraint="allow_new_deities",
                    )
                )

        # Validate field-by-field immutability
        soft_guard_mutable = {"name", "epithet", "ascended_from"} if ascension_allowed else set()
        for fname, new_val in proposed_changes.items():
            if fname in soft_guard_mutable:
                continue
            if self.registry.is_immutable(canonical_key, fname):
                current_val = ent.attributes.get(fname, getattr(ent, fname, None) if hasattr(ent, fname) else None)
                if current_val != new_val:
                    violations.append(
                        CanonViolation(
                            code="IMMUTABLE_FIELD_MUTATION",
                            message=(
                                f"Cannot modify immutable field '{fname}' on canon deity '{ent.name}' "
                                f"({current_val!r} -> {new_val!r})."
                            ),
                            entity_id=canonical_key,
                            constraint="allow_modify_immutable_entities",
                            field_name=fname,
                        )
                    )

        return self.enforce(ValidationResult(valid=not violations, violations=violations))

    def validate_race(
        self,
        subrace_id: str,
        race_name: str | None = None,
        *,
        is_emergent: bool = False,
    ) -> ValidationResult:
        """Validate whether a race/subrace is permitted by canon constraints."""
        violations: list[CanonViolation] = []
        canon_races = self.registry.canonical_race_ids()

        if subrace_id not in canon_races:
            if not self.registry.constraints.allow_new_races:
                violations.append(
                    CanonViolation(
                        code="NEW_RACE_FORBIDDEN",
                        message=(
                            f"Generator attempted to use unregistered race '{race_name or subrace_id}' "
                            f"(subrace_id='{subrace_id}') while allow_new_races=False."
                        ),
                        entity_id=f"race:{subrace_id}",
                        constraint="allow_new_races",
                    )
                )
        elif is_emergent and not self.registry.constraints.allow_emergent_canonical_races:
            violations.append(
                CanonViolation(
                    code="EMERGENT_RACE_DISABLED",
                    message=(
                        f"Emergent canonical race '{subrace_id}' is blocked because "
                        f"allow_emergent_canonical_races=False."
                    ),
                    entity_id=f"race:{subrace_id}",
                    constraint="allow_emergent_canonical_races",
                )
            )

        return self.enforce(ValidationResult(valid=not violations, violations=violations))

    def validate_artifact(
        self,
        name: str,
        archetype: str,
        *,
        existing_names: set[str] | None = None,
        current_count: int = 0,
    ) -> ValidationResult:
        """Validate forging/spawning a legendary artifact against uniqueness and cap rules."""
        violations: list[CanonViolation] = []

        if current_count >= self.registry.constraints.max_legendary_artifacts:
            violations.append(
                CanonViolation(
                    code="ARTIFACT_LIMIT_EXCEEDED",
                    message=(
                        f"Artifact cap ({self.registry.constraints.max_legendary_artifacts}) reached; "
                        f"cannot forge '{name}'."
                    ),
                    constraint="max_legendary_artifacts",
                )
            )

        existing_lower = {n.strip().lower() for n in (existing_names or set())}
        canon_art = self.registry.find_entity_by_name(name, entity_type=CanonEntityType.UNIQUE_ARTIFACT)

        if name.strip().lower() in existing_lower:
            if not self.registry.constraints.allow_duplicate_unique_artifacts:
                violations.append(
                    CanonViolation(
                        code="DUPLICATE_UNIQUE_ARTIFACT",
                        message=f"Unique artifact '{name}' already exists in the world and cannot be duplicated.",
                        entity_id=canon_art.id if canon_art else None,
                        constraint="allow_duplicate_unique_artifacts",
                    )
                )
        elif canon_art is not None:
            expected_arch = canon_art.attributes.get("archetype")
            if expected_arch and str(expected_arch) != archetype and not self.registry.constraints.allow_modify_immutable_entities:
                violations.append(
                    CanonViolation(
                        code="CANON_ARTIFACT_ARCHETYPE_MISMATCH",
                        message=(
                            f"Canonical unique artifact '{name}' must have archetype '{expected_arch}', "
                            f"not '{archetype}'."
                        ),
                        entity_id=canon_art.id,
                        constraint="allow_modify_immutable_entities",
                        field_name="archetype",
                    )
                )

        return self.enforce(ValidationResult(valid=not violations, violations=violations))

    def validate_entity_mutation(
        self,
        entity_id: str,
        proposed_changes: dict[str, Any],
    ) -> ValidationResult:
        """Generic guard preventing unauthorized mutation of any immutable CanonEntity."""
        ent = self.registry.get_entity(entity_id)
        if ent is None or not ent.immutable or self.registry.constraints.allow_modify_immutable_entities:
            return self.enforce(ValidationResult(valid=True))

        violations: list[CanonViolation] = []
        for fname, new_val in proposed_changes.items():
            if self.registry.is_immutable(entity_id, fname):
                current_val = ent.attributes.get(fname, getattr(ent, fname, None) if hasattr(ent, fname) else None)
                if current_val != new_val:
                    violations.append(
                        CanonViolation(
                            code="IMMUTABLE_ENTITY_MUTATION",
                            message=(
                                f"Cannot alter immutable field '{fname}' on canon {ent.entity_type.value} "
                                f"'{ent.name}' ({entity_id})."
                            ),
                            entity_id=entity_id,
                            constraint="allow_modify_immutable_entities",
                            field_name=fname,
                        )
                    )
        return self.enforce(ValidationResult(valid=not violations, violations=violations))

    def validate_historical_event(
        self,
        *,
        year: int,
        event_type: str,
        summary: str = "",
        target_anchor_id: str | None = None,
        fact_overrides: dict[str, Any] | None = None,
    ) -> ValidationResult:
        """Protect Historical Anchors from being altered, rescheduled, or contradicted."""
        if self.registry.constraints.allow_alter_historical_anchors:
            return self.enforce(ValidationResult(valid=True))

        violations: list[CanonViolation] = []
        overrides = fact_overrides or {}

        anchors_to_check: list[HistoricalAnchor] = []
        if target_anchor_id is not None:
            anc = self.registry.get_anchor(target_anchor_id)
            if anc is not None:
                anchors_to_check.append(anc)
        else:
            for anc in self.registry.list_anchors():
                if anc.event_type == event_type and (anc.year == year or bool(overrides)):
                    anchors_to_check.append(anc)
                elif overrides and any(k in anc.immutable_facts for k in overrides):
                    anchors_to_check.append(anc)

        for anc in anchors_to_check:
            if target_anchor_id is not None and year != anc.year:
                violations.append(
                    CanonViolation(
                        code="HISTORICAL_ANCHOR_RESCHEDULED",
                        message=(
                            f"Cannot move protected historical anchor '{anc.name}' ({anc.id}) "
                            f"from Year {anc.year} to Year {year}."
                        ),
                        entity_id=anc.id,
                        constraint="allow_alter_historical_anchors",
                        field_name="year",
                    )
                )
            if target_anchor_id is not None and event_type != anc.event_type:
                violations.append(
                    CanonViolation(
                        code="HISTORICAL_ANCHOR_TYPE_ALTERED",
                        message=(
                            f"Cannot alter event_type of historical anchor '{anc.name}' "
                            f"from '{anc.event_type}' to '{event_type}'."
                        ),
                        entity_id=anc.id,
                        constraint="allow_alter_historical_anchors",
                        field_name="event_type",
                    )
                )
            for fact_key, proposed_val in overrides.items():
                if fact_key in anc.immutable_facts and anc.immutable_facts[fact_key] != proposed_val:
                    violations.append(
                        CanonViolation(
                            code="HISTORICAL_ANCHOR_FACT_CONTRADICTION",
                            message=(
                                f"Generated content contradicts immutable fact '{fact_key}' of historical anchor "
                                f"'{anc.name}' (canon={anc.immutable_facts[fact_key]!r}, proposed={proposed_val!r})."
                            ),
                            entity_id=anc.id,
                            constraint="allow_alter_historical_anchors",
                            field_name=fact_key,
                        )
                    )

        return self.enforce(ValidationResult(valid=not violations, violations=violations))

    def validate_species(
        self,
        species_id: str,
        name: str,
        *,
        proposed_changes: dict[str, Any] | None = None,
    ) -> ValidationResult:
        """Protect established canonical species definitions from unauthorized overwrite."""
        norm_id = species_id.removeprefix("species:")
        canonical_key = f"species:{norm_id}"
        existing = self.registry.get_entity(canonical_key)
        if existing is None:
            by_name = self.registry.find_entity_by_name(name, entity_type=CanonEntityType.SPECIES)
            if by_name is not None:
                existing = by_name
                canonical_key = by_name.id
        if existing is not None and proposed_changes:
            return self.validate_entity_mutation(canonical_key, proposed_changes)
        if existing is not None and existing.immutable and not self.registry.constraints.allow_modify_immutable_entities:
            return self.enforce(
                ValidationResult(
                    valid=False,
                    violations=[
                        CanonViolation(
                            code="CANON_SPECIES_IMMUTABLE",
                            message=f"Canonical species '{existing.name}' ({canonical_key}) is immutable and cannot be overwritten.",
                            entity_id=canonical_key,
                            constraint="allow_modify_immutable_entities",
                        )
                    ],
                )
            )
        return self.enforce(ValidationResult(valid=True))

    def validate_religious_doctrine(
        self,
        *,
        deity_id: str,
        doctrine_name: str,
        claimed_domain: str | None = None,
        claimed_alignment: str | None = None,
        denies_deity_existence: bool = False,
    ) -> ValidationResult:
        """Validate a regional religious doctrine variation against canonical DEITY records (Phase 9.3).

        Variations in liturgy, emphasis, or social interpretation are allowed as long as they do not
        invent a non-canonical deity, alter the deity's immutable domain/alignment, or deny canon.
        """
        violations: list[CanonViolation] = []
        norm_id = deity_id.removeprefix("deity:")
        canon_ids = self.registry.canonical_deity_ids()
        canonical_key = f"deity:{norm_id}"
        ent = self.registry.get_entity(canonical_key)

        if norm_id not in canon_ids and not self.registry.constraints.allow_new_deities:
            violations.append(
                CanonViolation(
                    code="DOCTRINE_NON_CANON_DEITY",
                    message=(
                        f"Doctrine '{doctrine_name}' references non-canonical deity '{norm_id}' "
                        f"while allow_new_deities=False."
                    ),
                    entity_id=canonical_key,
                    constraint="allow_new_deities",
                )
            )
        if denies_deity_existence and ent is not None and not self.registry.constraints.allow_modify_immutable_entities:
            violations.append(
                CanonViolation(
                    code="DOCTRINE_CANON_DENIAL",
                    message=f"Doctrine '{doctrine_name}' denies the canonical existence of deity '{ent.name}' ({norm_id}).",
                    entity_id=canonical_key,
                    constraint="allow_modify_immutable_entities",
                )
            )
        if ent is not None and not self.registry.constraints.allow_modify_immutable_entities:
            canon_domain = ent.attributes.get("domain")
            if (
                claimed_domain is not None
                and canon_domain is not None
                and str(claimed_domain).strip().upper() != str(canon_domain).strip().upper()
            ):
                violations.append(
                    CanonViolation(
                        code="DOCTRINE_DOMAIN_CONTRADICTION",
                        message=(
                            f"Doctrine '{doctrine_name}' contradicts canonical domain of '{ent.name}' "
                            f"(canon={canon_domain!r}, claimed={claimed_domain!r})."
                        ),
                        entity_id=canonical_key,
                        constraint="allow_modify_immutable_entities",
                        field_name="domain",
                    )
                )
            canon_align = ent.attributes.get("alignment")
            if (
                claimed_alignment is not None
                and canon_align is not None
                and str(claimed_alignment).strip().upper() != str(canon_align).strip().upper()
            ):
                violations.append(
                    CanonViolation(
                        code="DOCTRINE_ALIGNMENT_CONTRADICTION",
                        message=(
                            f"Doctrine '{doctrine_name}' contradicts canonical alignment of '{ent.name}' "
                            f"(canon={canon_align!r}, claimed={claimed_alignment!r})."
                        ),
                        entity_id=canonical_key,
                        constraint="allow_modify_immutable_entities",
                        field_name="alignment",
                    )
                )

        return self.enforce(ValidationResult(valid=not violations, violations=violations))

    def validate_magical_discovery(
        self,
        *,
        name: str,
        category: str,
        school: str,
        bypasses_weave: bool = False,
        ignores_dead_magic: bool = False,
        alters_ley_line_count: bool = False,
        targets_deity_overthrow: bool = False,
        weave_cost: float = 0.0,
        ley_line_count_after: int = 4,
    ) -> ValidationResult:
        """Validate a magical research discovery against canonical MAGICAL_LAW rules (Phase 9.6).

        Enforces `magic_law:the_weave` (no bypassing The Weave or Dead Magic Zones, forbidden experiments
        must incur real Weave cost) and `magic_law:ley_conduits` (continental Ley Line count stays canonical).
        """
        if self.registry.constraints.allow_break_magical_laws:
            return self.enforce(ValidationResult(valid=True))

        violations: list[CanonViolation] = []
        weave_law = self.registry.get_entity("magic_law:the_weave")
        ley_law = self.registry.get_entity("magic_law:ley_conduits")
        expected_ley_count = int(ley_law.attributes.get("ley_line_count", 4)) if ley_law is not None else 4

        if bypasses_weave:
            violations.append(
                CanonViolation(
                    code="MAGIC_LAW_WEAVE_BYPASS",
                    message=(
                        f"Magical discovery '{name}' ({category}/{school}) attempts to bypass The Weave, "
                        f"violating '{weave_law.name if weave_law else 'Law of The Weave'}'."
                    ),
                    entity_id="magic_law:the_weave",
                    constraint="allow_break_magical_laws",
                )
            )
        if ignores_dead_magic:
            violations.append(
                CanonViolation(
                    code="MAGIC_LAW_DMZ_BYPASS",
                    message=(
                        f"Magical discovery '{name}' ({category}/{school}) claims to function inside Dead Magic Zones "
                        f"or Spellplague blackouts, violating '{weave_law.name if weave_law else 'Law of The Weave'}'."
                    ),
                    entity_id="magic_law:the_weave",
                    constraint="allow_break_magical_laws",
                )
            )
        if alters_ley_line_count or ley_line_count_after != expected_ley_count:
            violations.append(
                CanonViolation(
                    code="MAGIC_LAW_LEY_COUNT_VIOLATION",
                    message=(
                        f"Magical discovery '{name}' would alter continental Ley Line count to {ley_line_count_after} "
                        f"(canonical={expected_ley_count}), violating '{ley_law.name if ley_law else 'Law of Continental Ley Meridians'}'."
                    ),
                    entity_id="magic_law:ley_conduits",
                    constraint="allow_break_magical_laws",
                    field_name="ley_line_count",
                )
            )
        if targets_deity_overthrow:
            violations.append(
                CanonViolation(
                    code="MAGIC_LAW_DEICIDE_FORBIDDEN",
                    message=(
                        f"Magical discovery '{name}' attempts to usurp or destroy an active canonical deity, "
                        f"violating canonical cosmological law."
                    ),
                    entity_id="magic_law:the_weave",
                    constraint="allow_break_magical_laws",
                )
            )
        if str(category).upper() == "FORBIDDEN_EXPERIMENT" and weave_cost <= 0.0:
            violations.append(
                CanonViolation(
                    code="MAGIC_LAW_FREE_FORBIDDEN_COST",
                    message=(
                        f"Forbidden experiment '{name}' must incur a positive Weave cost (> 0.0) under "
                        f"'{weave_law.name if weave_law else 'Law of The Weave'}'."
                    ),
                    entity_id="magic_law:the_weave",
                    constraint="allow_break_magical_laws",
                )
            )

        return self.enforce(ValidationResult(valid=not violations, violations=violations))

    def validate_world_state(self, world: Any) -> ValidationResult:
        """Audit live World state against the registered canon (deities, races, artifacts, anchors)."""
        violations: list[CanonViolation] = []
        canon_deities = self.registry.canonical_deity_ids()
        canon_races = self.registry.canonical_race_ids()

        # 1. Pantheon integrity
        if hasattr(world, "pantheon") and world.pantheon:
            if not self.registry.constraints.allow_new_deities:
                for did, deity in world.pantheon.items():
                    if did not in canon_deities:
                        violations.append(
                            CanonViolation(
                                code="UNAUTHORIZED_DEITY_IN_WORLD",
                                message=f"Non-canonical deity '{deity.name}' (id='{did}') found in world.pantheon.",
                                entity_id=f"deity:{did}",
                                constraint="allow_new_deities",
                            )
                        )
                    else:
                        ent = self.registry.get_entity(f"deity:{did}")
                        if ent is not None and ent.attributes.get("domain") != deity.domain:
                            violations.append(
                                CanonViolation(
                                    code="DEITY_DOMAIN_CORRUPTED",
                                    message=f"Canonical deity '{did}' domain changed from {ent.attributes.get('domain')} to {deity.domain}.",
                                    entity_id=ent.id,
                                    constraint="allow_modify_immutable_entities",
                                    field_name="domain",
                                )
                            )

        # 2. Race integrity across living settlements
        if hasattr(world, "settlements") and not self.registry.constraints.allow_new_races:
            for s in world.settlements.values():
                if s.subrace_id not in canon_races:
                    violations.append(
                        CanonViolation(
                            code="UNAUTHORIZED_RACE_IN_WORLD",
                            message=f"Settlement '{s.name}' uses non-canonical subrace '{s.subrace_id}'.",
                            entity_id=f"race:{s.subrace_id}",
                            constraint="allow_new_races",
                        )
                    )

        # 3. Unique artifact duplicate check
        if hasattr(world, "artifacts") and not self.registry.constraints.allow_duplicate_unique_artifacts:
            seen: dict[str, int] = {}
            for art in world.artifacts.values():
                key = art.name.strip().lower()
                if key in seen:
                    violations.append(
                        CanonViolation(
                            code="DUPLICATE_ARTIFACT_IN_WORLD",
                            message=f"Duplicate unique artifact name '{art.name}' detected in world.artifacts.",
                            constraint="allow_duplicate_unique_artifacts",
                        )
                    )
                seen[key] = art.id

        # 4. Canonical Geographic Feature integrity
        wm = getattr(world, "world_map", None)
        if wm is not None and hasattr(wm, "tile_at"):
            for pin in extract_geography_pins(self.registry):
                if not pin.get("lock_biome", True):
                    continue
                tile = wm.tile_at(pin["x"], pin["y"])
                req_biome = pin.get("biome")
                if req_biome and tile.biome.value != str(req_biome):
                    violations.append(
                        CanonViolation(
                            code="CANON_GEOGRAPHY_BIOME_VIOLATION",
                            message=(
                                f"Canonical geographic feature '{pin['name']}' ({pin['id']}) at "
                                f"({pin['x']}, {pin['y']}) expected biome '{req_biome}', found '{tile.biome.value}'."
                            ),
                            entity_id=pin["id"],
                            constraint="allow_modify_immutable_entities",
                            field_name="biome",
                        )
                    )
                req_landform = pin.get("landform")
                tile_lf = getattr(tile, "landform", None)
                tile_lf_val = tile_lf.value if hasattr(tile_lf, "value") else tile_lf
                if req_landform and tile_lf_val is not None and str(tile_lf_val) != str(req_landform):
                    violations.append(
                        CanonViolation(
                            code="CANON_GEOGRAPHY_LANDFORM_VIOLATION",
                            message=(
                                f"Canonical geographic feature '{pin['name']}' ({pin['id']}) at "
                                f"({pin['x']}, {pin['y']}) expected landform '{req_landform}', found '{tile_lf_val}'."
                            ),
                            entity_id=pin["id"],
                            constraint="allow_modify_immutable_entities",
                            field_name="landform",
                        )
                    )

        return self.enforce(ValidationResult(valid=not violations, violations=violations))


def extract_geography_pins(registry: CanonRegistry) -> list[dict[str, Any]]:
    """Extract deterministic sorted canonical geographic feature pin definitions from CanonRegistry."""
    pins: list[dict[str, Any]] = []
    for ent in registry.list_entities(CanonEntityType.GEOGRAPHIC_FEATURE):
        attrs = ent.attributes
        if "x" not in attrs or "y" not in attrs:
            continue
        pins.append(
            {
                "id": ent.id,
                "name": ent.name,
                "x": int(attrs["x"]),
                "y": int(attrs["y"]),
                "radius": int(attrs.get("radius", 2)),
                "biome": str(attrs["biome"]) if attrs.get("biome") else None,
                "landform": str(attrs["landform"]) if attrs.get("landform") else None,
                "min_elevation": (
                    float(attrs["min_elevation"]) if attrs.get("min_elevation") is not None else None
                ),
                "max_elevation": (
                    float(attrs["max_elevation"]) if attrs.get("max_elevation") is not None else None
                ),
                "lock_biome": bool(attrs.get("lock_biome", True)),
                "ensure_resources": {
                    str(k): float(v) for k, v in dict(attrs.get("ensure_resources", {})).items()
                },
            }
        )
    return pins


def _bootstrap_pantheon_entities(registry: CanonRegistry) -> None:
    """Auto-register the 10 canonical deities from pantheon.json into the CanonRegistry."""
    pantheon_path = Path(__file__).with_name("pantheon.json")
    raw = json.loads(pantheon_path.read_text(encoding="utf-8"))
    for d in raw.get("deities", []):
        did = str(d["id"])
        entity = CanonEntity(
            id=f"deity:{did}",
            entity_type=CanonEntityType.DEITY,
            name=str(d["name"]),
            immutable=True,
            summary=f"{d['name']}, {d['epithet']} — canonical deity of the {d['domain']} domain ({d['alignment']}).",
            immutable_fields=("id", "name", "epithet", "domain", "alignment", "orthodox_sect"),
            attributes={
                "domain_id": did,
                "name": str(d["name"]),
                "epithet": str(d["epithet"]),
                "domain": str(d["domain"]),
                "alignment": str(d["alignment"]),
                "orthodox_sect": str(d.get("orthodox_sect", "")),
                "preferred_races": list(d.get("preferred_races", [])),
            },
            tags=("pantheon", str(d["alignment"]).lower(), str(d["domain"]).lower()),
            era="Primordial",
            source="pantheon.json",
        )
        registry.register_entity(entity, allow_override=True)


def _bootstrap_race_entities(registry: CanonRegistry) -> None:
    """Auto-register all canonical races/subraces from races.json into the CanonRegistry."""
    races_path = Path(__file__).with_name("races.json")
    raw = json.loads(races_path.read_text(encoding="utf-8"))
    for r in raw.get("races", []):
        rid = str(r["id"])
        emergent = bool(r.get("emergent", False))
        entity = CanonEntity(
            id=f"race:{rid}",
            entity_type=CanonEntityType.RACE,
            name=str(r["subrace"]),
            immutable=True,
            summary=(
                f"Canonical {'emergent ' if emergent else ''}subrace of {r['race']} "
                f"(lifespan {r['lifespan_min']}-{r['lifespan_max']}y)."
            ),
            immutable_fields=("id", "race", "subrace", "emergent"),
            attributes={
                "subrace_id": rid,
                "race": str(r["race"]),
                "subrace": str(r["subrace"]),
                "lifespan_min": int(r["lifespan_min"]),
                "lifespan_max": int(r["lifespan_max"]),
                "emergent": emergent,
                "preferred_biomes": list(r.get("preferred_biomes", [])),
            },
            tags=("race", "emergent" if emergent else "native", str(r["race"]).lower()),
            era="Age of Arrival" if not emergent else "Emergent",
            source="races.json",
        )
        registry.register_entity(entity, allow_override=True)


def _bootstrap_species_entities(registry: CanonRegistry) -> None:
    """Auto-register all established canonical species from species_catalog.json into CanonRegistry."""
    path = Path(__file__).with_name("species_catalog.json")
    if not path.exists():
        return
    raw = json.loads(path.read_text(encoding="utf-8"))
    for sp in raw.get("species", []):
        if not sp.get("canonical", False):
            continue
        sid = str(sp["id"])
        entity = CanonEntity(
            id=f"species:{sid}",
            entity_type=CanonEntityType.SPECIES,
            name=str(sp["name"]),
            immutable=True,
            summary=(
                f"Canonical {sp['category']} ({sp['trophic_role']}) inhabiting "
                f"{', '.join(sp.get('habitat', {}).get('biomes', []))}."
            ),
            immutable_fields=("id", "name", "category", "trophic_role"),
            attributes={
                "species_id": sid,
                "name": str(sp["name"]),
                "category": str(sp["category"]),
                "trophic_role": str(sp["trophic_role"]),
                "biomes": list(sp.get("habitat", {}).get("biomes", [])),
            },
            tags=("ecology", "species", str(sp["category"]).lower(), str(sp["trophic_role"]).lower()),
            era="Primordial",
            source="species_catalog.json",
        )
        registry.register_entity(entity, allow_override=True)


def load_default_canon(*, strict: bool = False) -> CanonRegistry:
    """Build the default CanonRegistry auto-synced with pantheon.json, races.json, species_catalog.json, and canon_default.json."""
    registry = CanonRegistry()
    _bootstrap_pantheon_entities(registry)
    _bootstrap_race_entities(registry)
    _bootstrap_species_entities(registry)

    default_path = Path(__file__).with_name("canon_default.json")
    if default_path.exists():
        payload = json.loads(default_path.read_text(encoding="utf-8"))
        registry.merge_dict(payload, source="canon_default.json", allow_override=True)

    if strict:
        registry.constraints.enforcement_mode = EnforcementMode.STRICT
    return registry


def load_canon_with_overlay(
    custom_path: str | Path | None = None,
    *,
    strict: bool = False,
) -> CanonRegistry:
    """Load the default CanonRegistry and optionally overlay a user-provided canon JSON file."""
    registry = load_default_canon(strict=False)
    if custom_path is not None:
        path = Path(custom_path)
        payload = json.loads(path.read_text(encoding="utf-8"))
        registry.merge_dict(payload, source=path.name, allow_override=True)
    if strict:
        registry.constraints.enforcement_mode = EnforcementMode.STRICT
    return registry
