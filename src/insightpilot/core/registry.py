"""Domain registry: discover domain packs and load their config and ingestor.

A domain pack is any folder under ``domains/`` containing ``config.yaml`` and ``ingest.py``.
Nothing in the core code names a specific domain.
"""

from __future__ import annotations

import importlib.util
import inspect
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from insightpilot.core.config import DomainConfig, load_config
from insightpilot.core.paths import DomainPaths, domain_paths, project_root
from insightpilot.ingest.base import BaseIngestor


class DomainNotFoundError(LookupError):
    """Raised when a requested domain pack does not exist."""


@dataclass(frozen=True)
class Domain:
    """A loaded domain pack."""

    config: DomainConfig
    paths: DomainPaths

    @property
    def name(self) -> str:
        """Domain slug."""
        return self.config.name

    def ingestor_class(self) -> type[BaseIngestor]:
        """Import ``ingest.py`` from the pack and return its single ``BaseIngestor`` subclass."""
        module_path = self.paths.pack_dir / "ingest.py"
        spec = importlib.util.spec_from_file_location(
            f"insightpilot_domain_{self.name}", module_path
        )
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot import {module_path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        classes = [
            obj
            for _, obj in inspect.getmembers(module, inspect.isclass)
            if issubclass(obj, BaseIngestor)
            and obj is not BaseIngestor
            and not inspect.isabstract(obj)
            and obj.__module__ == module.__name__
        ]
        if len(classes) != 1:
            raise ImportError(f"{module_path} must define exactly one BaseIngestor subclass")
        return classes[0]


def list_domains(root: Path | None = None) -> list[str]:
    """Names of all domain packs, sorted."""
    base = (root or project_root()) / "domains"
    return sorted(p.name for p in base.iterdir() if (p / "config.yaml").is_file())


@cache
def _load(name: str, root: Path) -> Domain:
    paths = domain_paths(name, root)
    cfg_path = paths.pack_dir / "config.yaml"
    if not cfg_path.is_file():
        raise DomainNotFoundError(f"Unknown domain '{name}'. Available: {list_domains(root)}")
    config = load_config(cfg_path)
    if config.name != name:
        raise ValueError(f"{cfg_path}: name '{config.name}' does not match folder '{name}'")
    return Domain(config=config, paths=paths)


def get_domain(name: str, root: Path | None = None) -> Domain:
    """Load (and cache) a domain pack by name."""
    return _load(name, (root or project_root()).resolve())
