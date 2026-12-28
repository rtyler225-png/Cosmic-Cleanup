"""Entity namespace for Cosmic Cleanup.

Concrete pygame sprite classes currently live in ``cosmic_cleanup.game`` to
preserve compatibility during the 0.27.0 refactor. Importing from here is the
forward-compatible path for future code.
"""

from __future__ import annotations


def __getattr__(name: str):
    if name in {"Player", "Debris", "Hazard", "PowerUp", "Projectile", "HubStation", "Inventory", "Skill", "GravityWell"}:
        from . import game

        return getattr(game, name)
    raise AttributeError(name)
