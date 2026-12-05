"""Central GeneratorRegistry with deterministic DAG dependency resolution (Step 2.4)."""

from __future__ import annotations

from typing import Any

from simworld.generation.base import BaseGenerator, GenerationResult
from simworld.generation.context import GenerationContext


class GeneratorRegistry:
    """Central registry storing, resolving, and executing all procedural generators."""

    def __init__(self) -> None:
        self._generators: dict[str, BaseGenerator] = {}

    def register(self, generator: BaseGenerator, *, replace: bool = False) -> BaseGenerator:
        if generator.name in self._generators and not replace:
            raise ValueError(f"Generator '{generator.name}' is already registered.")
        self._generators[generator.name] = generator
        return generator

    def get(self, name: str) -> BaseGenerator:
        if name not in self._generators:
            raise KeyError(f"Unknown generator '{name}'.")
        return self._generators[name]

    def has(self, name: str) -> bool:
        return name in self._generators

    def list_generators(self, domain: str | None = None) -> list[BaseGenerator]:
        items = [self._generators[k] for k in sorted(self._generators.keys())]
        if domain is not None:
            items = [g for g in items if g.domain == domain]
        return items

    def version_manifest(self) -> dict[str, str]:
        """Return a sorted mapping of {generator_name: generator_version}."""
        return {k: self._generators[k].version for k in sorted(self._generators.keys())}

    def resolve_execution_order(self, targets: list[str] | None = None) -> list[BaseGenerator]:
        """Compute deterministic topological order for all generators (or a target subset & its transitive deps)."""
        if targets is None:
            needed = set(self._generators.keys())
        else:
            needed = set()
            stack = list(targets)
            while stack:
                cur = stack.pop()
                if cur not in self._generators:
                    raise ValueError(f"Generator '{cur}' is not registered.")
                if cur in needed:
                    continue
                needed.add(cur)
                for dep in self._generators[cur].dependencies:
                    stack.append(dep)

        # Validate all dependencies exist
        for name in sorted(needed):
            for dep in self._generators[name].dependencies:
                if dep not in self._generators:
                    raise ValueError(f"Generator '{name}' depends on unregistered generator '{dep}'.")

        # Deterministic Kahn topological sort with lexicographic tie-breaking
        in_degree: dict[str, int] = {name: 0 for name in needed}
        dependents: dict[str, list[str]] = {name: [] for name in needed}
        for name in sorted(needed):
            for dep in self._generators[name].dependencies:
                if dep in needed:
                    in_degree[name] += 1
                    dependents[dep].append(name)

        ready: list[str] = sorted(name for name, deg in in_degree.items() if deg == 0)
        ordered: list[BaseGenerator] = []

        while ready:
            cur = ready.pop(0)
            ordered.append(self._generators[cur])
            for nxt in sorted(dependents[cur]):
                in_degree[nxt] -= 1
                if in_degree[nxt] == 0:
                    ready.append(nxt)
                    ready.sort()

        if len(ordered) != len(needed):
            remaining = sorted(needed - {g.name for g in ordered})
            raise ValueError(f"Circular dependency detected among generators: {', '.join(remaining)}")

        return ordered

    def run_generator(
        self,
        name: str,
        context: GenerationContext,
        *,
        scope_key: str = "root",
        **params: Any,
    ) -> GenerationResult:
        gen = self.get(name)
        return gen.run(context, scope_key=scope_key, **params)

    def run_pipeline(
        self,
        context: GenerationContext,
        targets: list[str] | None = None,
        *,
        scope_key: str = "root",
    ) -> dict[str, GenerationResult]:
        """Execute generators in deterministic dependency order and return their GenerationResults."""
        order = self.resolve_execution_order(targets)
        results: dict[str, GenerationResult] = {}
        for gen in order:
            res = gen.run(context, scope_key=scope_key)
            results[gen.name] = res
            context.shared_artifacts[gen.name] = res.outputs
        return results
