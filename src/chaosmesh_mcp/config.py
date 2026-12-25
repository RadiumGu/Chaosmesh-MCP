"""Server settings, read once from environment variables."""

import os
from dataclasses import dataclass

from chaosmesh_mcp.validation import parse_duration

SYSTEM_NAMESPACES = frozenset({"kube-system", "kube-public", "kube-node-lease"})


@dataclass(frozen=True)
class Settings:
    chaos_mesh_namespace: str = "chaos-mesh"
    # Empty means "any namespace except the protected ones".
    allowed_namespaces: frozenset[str] = frozenset()
    max_duration: str = "1h"

    @property
    def protected_namespaces(self) -> frozenset[str]:
        return SYSTEM_NAMESPACES | {self.chaos_mesh_namespace}

    @classmethod
    def from_env(cls) -> "Settings":
        allowed = os.environ.get("CHAOS_ALLOWED_NAMESPACES", "")
        max_duration = os.environ.get("CHAOS_MAX_DURATION", cls.max_duration)
        parse_duration(max_duration, "CHAOS_MAX_DURATION")
        return cls(
            chaos_mesh_namespace=os.environ.get("CHAOS_MESH_NAMESPACE", cls.chaos_mesh_namespace),
            allowed_namespaces=frozenset(n.strip() for n in allowed.split(",") if n.strip()),
            max_duration=max_duration,
        )
