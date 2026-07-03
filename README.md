# Rocket Hopper

A retro 2000s-style 2D rocket **launch & land** game, built with Python + pygame.
Fly a 3-legged hop demonstrator off a desert launchpad, climb to the 100 m
target altitude and land back on the pad — softly, upright, and before the
propellant runs out. Wind, gimbaled engines and shifting mass make it tricky.

Runs on **Windows / Linux / macOS** for development and on a **Raspberry Pi 3B+**
with USB arcade buttons for the real cabinet experience.

![Loading screen](assets/loading_screen.png)

## Features

- 90s-style pixel-art loading screen with a real progress bar (assets are
  synthesized while it fills)
- Procedurally synthesized rock-guitar theme and all sound effects — no sound
  files needed (ignition, engine rumble, touchdown, explosion, jingles, menu blips)
- Main menu (Start Game / Settings / Quit) driven by arcade buttons or keyboard
- Settings screen to assign USB arcade buttons / joystick to any game function:
  `Select, ESC, Up, Down, Left, Right, Fire, Abort` (saved to `config/controls.json`)
- 4-layer parallax desert-at-sunset background: sandy ground with concrete
  launchpad, flashing pad light, wind-reactive cloth flag and cacti; far hills;
  distant mountains; evening sky with wind-driven clouds that darkens after the
  rocket climbs above the target altitude
- Real rigid-body physics: gravity, two gimbaled engines (torque from TVC),
  wind force at the center of pressure, mass reduction as propellant burns
- Live HUD (right 15% of the screen): time from launch, altitude, fuel and
  oxidizer mass, wind, distance from pad, velocity, tilt, TVC and throttle —
  plus a rocket cross-section with 1 fuel tank, 3 oxidizer tanks and the two
  engines mirroring the actual gimbal angle and propellant levels
- Fireball-style explosion with smoke, hot sparks, screen shake and flash when
  things go wrong

## Running on Windows (development / testing)

1. Install [Python 3.9+](https://www.python.org/downloads/) — during install,
   tick **"Add python.exe to PATH"**.
2. Open *Command Prompt* (or PowerShell) in the project folder and run:

   ```bat
   python -m pip install -r requirements.txt
   python main.py
   ```

That's it. A 1280x720 window opens with the loading screen.

## Running from Cursor IDE

1. Open the project folder in Cursor.
2. Open Cursor's terminal and install dependencies once:

   ```bash
   python -m pip install -r requirements.txt
   ```

3. Press **Run and Debug** (`Ctrl+Shift+D` / `Cmd+Shift+D`), choose
   **Rocket Hopper**, and press the green play button.

The repository includes `.vscode/launch.json`, so Cursor can run `main.py`
with the correct working directory. A second debug profile,
**Rocket Hopper - Headless Smoke Test**, runs the automated SDL dummy-driver
smoke test and writes screenshots to `.tmp_screenshots`.

### Keyboard controls (always active)

| Key         | Function |
|-------------|----------|
| Arrow Up/Down | Menu navigation / thrust up-down |
| Arrow Left/Right | Engine gimbal (TVC) left/right; released keys auto-center the engines |
| Enter       | Select |
| Esc         | Back / quit round to menu |
| Space       | Fire (ignite / cut engines) |
| X           | Abort (flight termination!) |

### USB arcade buttons / joystick

Plug in the USB encoder, start the game, open **Settings** and select a
function, then press the physical button (or push the joystick direction) you
want to assign to it. Bindings are stored in `config/controls.json`.

## How to play

1. Press **Fire** — the engines ignite at full throttle and the rocket lifts off.
2. Climb to the dashed target line at 100 m — it turns **green** with a chime.
3. Throttle with **Up/Down**, balance with **Left/Right** (the engines gimbal ±7°
   and return to neutral at the same TVC rate when released). Watch the wind —
   it pushes and rotates the rocket, and it changes every round.
4. Descend and touch down **on the pad**, slower than 2.5 m/s and tilted less
   than 5°. Too fast → explosion. Too tilted → tip-over → explosion.
   Out of propellant → free fall → explosion.
5. Each round auto-restarts. **Esc** returns to the menu.

## Game configuration (offline)

All physics and gameplay parameters live in
[`config/game_config.json`](config/game_config.json): rocket mass, thrust
limits, TVC deflection/rate, propellant masses, burn times and the propellant
flow multiplier (currently 0.7), target altitude, wind maximum, landing
tolerances, display resolution, volumes, etc.
Edit the file and restart the game — nothing is configurable in-game except
the button bindings.

## Running on Raspberry Pi 3B+

Qualify on PC first (per plan); then on Raspberry Pi OS:

```bash
sudo apt update
sudo apt install -y python3-pygame python3-numpy   # SDL2-based pygame
cd rocket-game
python3 main.py
```

Tips for the Pi:

- Set `"fullscreen": true` in `config/game_config.json` for the cabinet.
- USB arcade button encoders (zero-delay boards) show up as standard USB
  joysticks — map them in the Settings screen exactly like on PC.
- If performance dips, lower `window_width`/`window_height` (the game renders
  internally at 640x360 and scales, so smaller windows cost nothing visually).
- To autostart on boot, add to `~/.config/lxsession/LXDE-pi/autostart`:
  `@/usr/bin/python3 /home/pi/rocket-game/main.py`

## Project layout

```
main.py                     entry point
config/game_config.json     offline game/physics configuration
config/controls.json        saved button bindings (created by Settings)
assets/loading_screen.png   pixel-art title image
rocket_hopper/
    game.py                 window, main loop, scene switching
    config.py               config loader
    audio.py                procedural music + SFX synthesis
    inputs.py               keyboard/joystick input + rebinding
    physics.py              rocket rigid-body simulation + wind
    world.py                parallax desert background + rocket sprite
    hud.py                  telemetry panel + rocket cross-section
    scenes/                 loading, menu, settings, gameplay
```
