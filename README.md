# Cosmic Cleanup

Version 0.28.0

Cosmic Cleanup is a casual arcade-style Pygame game where you pilot a space janitor ship, collect debris, avoid hazards, upgrade your ship, and build momentum through longer cleanup runs.

## Run The Game

```powershell
pip install -r requirements.txt
python main.py
```

You can also run the package entrypoint:

```powershell
python -m cosmic_cleanup
```

## Dependencies

Required runtime packages:

- `pygame`
- `pygame_gui`

Optional diagnostics packages:

- `psutil`
- `GPUtil`

The older README listed several experimental libraries that are not imported by the game. They are no longer required.

## Project Layout

- `cosmic_cleanup/`: game source package
- `assets/images/`: sprites, logo, and background images
- `assets/audio/sfx/`: sound effects
- `assets/audio/music/`: background music
- `data/profiles/`: player save profiles
- `data/logs/`: runtime and performance logs
- `docs/`: version notes, feature checklists, and archived maintenance notes
- `reports/`: generated diagnostics output
- `tests/`: regression tests

## Controls

- `W` / `Up Arrow`: forward thrust
- `S` / `Down Arrow`: reverse thrust
- `A` / `Left Arrow`: rotate left
- `D` / `Right Arrow`: rotate right
- `Shift`: emergency boost
- `Ctrl`: drift brake
- `Space`: fire current junk-cannon ammo
- `1`, `2`, `3`: select basic, explosive, or piercing ammo
- `Tab`: open inventory
- `P` or `Esc`: pause during play
- `F3`: toggle developer stats

## Features

- Zero-g inertia movement with emergency boost, fuel, heat, and cooldown management
- Debris collection, contracts, sector events, combos, XP leveling, credits, salvage, crafting, and ammo
- Hazards, power-ups, hub station menus, upgrades, skill tree progression, and profile saves
- Versioned JSON saves in `data/profiles/profileN/save.json`, with legacy text-save loading still supported
- Persistent settings in `data/settings.json` for volume, resolution, difficulty, and performance logging
- Structured logging in `data/logs/` for diagnostics

## Developer Checks

```powershell
python -m compileall -q main.py cosmic_cleanup
python -m unittest discover -s tests
```

The tests use SDL dummy video/audio drivers so they can run headlessly.
