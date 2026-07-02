# Rocket Hopper

A retro 2D "launch & land" arcade game built with Python + pygame. It is a single,
self-contained desktop process — no client/server split, no database, no network
services. See `README.md` for gameplay, controls and configuration.

## Cursor Cloud specific instructions

- **Dependencies** are installed by the startup update script (`pip install -r requirements.txt`:
  `pygame` + `numpy`). No system packages are required beyond what the cloud image already
  provides; the `pygame` wheel bundles SDL2.
- **Single service:** the whole product is one process, `python main.py`, which opens a
  1280x720 window (rendered internally at 640x360 and scaled).
- **No audio device exists on the cloud VM.** Running `python main.py` as-is crashes during
  loading with `pygame.error: mixer not initialized` (procedural audio calls
  `pygame.sndarray.make_sound`). To run the interactive game here you MUST use the SDL dummy
  audio driver, and point SDL at the VNC display `:1`:
  `DISPLAY=:1 SDL_AUDIODRIVER=dummy python main.py`
- **Headless end-to-end test / CI:** `python tools/smoke_test.py [outdir]` exercises every
  scene + the physics and writes screenshots. It sets `SDL_VIDEODRIVER=dummy` and
  `SDL_AUDIODRIVER=dummy` itself, so it needs neither a display nor audio. This is the fastest
  way to validate changes end-to-end; it prints `ALL SMOKE TESTS PASSED` on success.
- **Lint:** there is no configured linter (no ruff/flake8/pylint config in the repo). Use
  `python -m py_compile main.py rocket_hopper/*.py rocket_hopper/scenes/*.py tools/*.py` as a
  basic syntax check.
- Control bindings are written at runtime to `config/controls.json` by the in-game Settings
  screen; gameplay/physics tuning lives in `config/game_config.json` (edit + restart).
