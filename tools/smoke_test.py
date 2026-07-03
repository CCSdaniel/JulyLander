#!/usr/bin/env python3
"""Headless smoke test: exercises every scene and the physics, saves screenshots.

Usage:  python tools/smoke_test.py [output_dir]
Runs with SDL dummy video/audio drivers, so it works on CI and over SSH.
"""

import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

from rocket_hopper.game import Game  # noqa: E402
from rocket_hopper.scenes import GameplayScene, MenuScene, SettingsScene  # noqa: E402


class FakeInputs:
    """Stands in for InputManager with scripted actions."""

    def __init__(self):
        self.script_pressed = set()
        self.script_held = set()
        self.joysticks = []
        self.bindings = {}
        self.captured_binding = None

    def pressed(self, action):
        return action in self.script_pressed

    def held(self, action):
        return action in self.script_held

    def any_pressed(self):
        return list(self.script_pressed)

    def start_capture(self):
        pass

    def end_capture(self):
        return None


def save(game, name, outdir):
    path = os.path.join(outdir, name + ".png")
    pygame.image.save(game.internal, path)
    print("  saved", path)


def main():
    outdir = sys.argv[1] if len(sys.argv) > 1 else "/tmp/rocket_shots"
    os.makedirs(outdir, exist_ok=True)

    print("== boot ==")
    game = Game()
    fake = FakeInputs()
    dt = 1.0 / 60.0

    print("== loading scene ==")
    # run all loading tasks
    guard = 0
    while game.scene.tasks and guard < 200:
        game.scene.update(dt, fake)
        guard += 1
    game.scene.draw(game.internal)
    save(game, "1_loading", outdir)
    assert game.scene.progress == 1.0, "loading did not complete"
    assert len(game.audio.sounds) >= 13, "not all sounds were built"

    print("== menu scene ==")
    game.scene = MenuScene(game)
    game.scene.update(dt, fake)
    game.scene.draw(game.internal)
    save(game, "2_menu", outdir)
    # navigate: down, down, up -> index 1 (Settings)
    fake.script_pressed = {"Down"}
    game.scene.update(dt, fake)
    fake.script_pressed = set()
    assert game.scene.index == 1

    print("== settings scene ==")
    game.scene = SettingsScene(game)
    game.scene.update(dt, fake)
    game.scene.draw(game.internal)
    save(game, "3_settings", outdir)

    print("== gameplay: scripted flight ==")
    game.scene = GameplayScene(game)
    scene = game.scene
    scene.wind.base = 6.0  # deterministic moderate wind
    sim = scene.sim

    scene.update(dt, fake)
    scene.draw(game.internal)
    save(game, "4_pad_ready", outdir)

    # ignite
    fake.script_pressed = {"Fire"}
    scene.update(dt, fake)
    fake.script_pressed = set()
    assert sim.engines_on, "engines did not ignite"
    assert scene.phase == "flight"

    # climb at full throttle until above target altitude
    frames = 0
    while sim.altitude < game.cfg.mission.target_altitude_m and frames < 60 * 40:
        # counteract wind-induced tilt with a PD gimbal command
        fake.script_held = set()
        gim_des = -(0.6 * sim.theta + 0.9 * sim.omega)
        gim_des = max(-sim.tvc_max, min(sim.tvc_max, gim_des))
        if sim.gimbal < gim_des - 0.006:
            fake.script_held.add("Right")
        elif sim.gimbal > gim_des + 0.006:
            fake.script_held.add("Left")
        scene.update(dt, fake)
        frames += 1
    print("  reached %.1f m in %.1f s (fuel %.1f kg, ox %.1f kg)" % (
        sim.altitude, frames * dt, sim.fuel, sim.oxidizer))
    assert scene.reached_target, "target flag not set"
    scene.draw(game.internal)
    save(game, "5_at_target", outdir)

    # cut engines and let it fall to a crash (tests explosion path)
    fake.script_pressed = {"Fire"}
    scene.update(dt, fake)
    fake.script_pressed = set()
    assert not sim.engines_on
    frames = 0
    while scene.phase == "flight" and frames < 60 * 30:
        scene.update(dt, fake)
        frames += 1
    print("  round ended with phase=%s result=%s" % (scene.phase, scene.result))
    assert scene.phase == "boom", "free fall should explode"
    scene.update(dt, fake)
    scene.draw(game.internal)
    save(game, "6_explosion", outdir)

    # wait for auto restart
    frames = 0
    while scene.phase in ("boom", "result") and frames < 60 * 10:
        scene.update(dt, fake)
        frames += 1
    assert scene.phase == "ready", "round did not auto-restart"
    print("  auto-restart OK")

    print("== gameplay: scripted soft landing ==")
    scene.new_round()
    scene.wind.base = 0.0
    scene.wind._gust_phase = 0.0
    sim = scene.sim
    fake.script_pressed = {"Fire"}
    scene.update(dt, fake)
    fake.script_pressed = set()

    # Velocity-tracking autopilot: choose desired total thrust, drive the
    # throttle towards it, and pulse the engines when even min thrust is too
    # much for the ever-lighter rocket (Lunar Lander style).
    frames = 0
    landed = False
    min_total = sim.min_thrust * sim.n_engines
    while frames < 60 * 120:
        fake.script_pressed = set()
        fake.script_held = set()

        if not scene.reached_target:
            v_des = 6.0
        else:
            v_des = -max(0.8, min(6.0, 0.72 * (sim.altitude ** 0.5)))
        thrust_des = sim.mass * (sim.g + 1.5 * (v_des - sim.vy))

        if thrust_des < min_total * 0.8:
            if sim.engines_on:
                fake.script_pressed.add("Fire")            # cut
        else:
            if not sim.engines_on:
                fake.script_pressed.add("Fire")            # (re)ignite
            current = max(sim.total_thrust(), min_total)
            if thrust_des > current + 200:
                fake.script_held.add("Up")
            elif thrust_des < current - 200:
                fake.script_held.add("Down")

        # cascaded PD: tilt setpoint nulls drift, gimbal setpoint tracks tilt
        theta_des = max(-0.06, min(0.06, -(0.004 * sim.x + 0.02 * sim.vx)))
        gim_des = -(0.6 * (sim.theta - theta_des) + 0.9 * sim.omega)
        gim_des = max(-sim.tvc_max, min(sim.tvc_max, gim_des))
        if sim.gimbal < gim_des - 0.006:
            fake.script_held.add("Right")
        elif sim.gimbal > gim_des + 0.006:
            fake.script_held.add("Left")

        scene.update(dt, fake)
        frames += 1
        if scene.phase not in ("ready", "flight"):
            landed = True
            break
    fake.script_pressed = set()
    print("  landing run: phase=%s result=%s x=%.2f vx=%.2f vy=%.2f tilt=%.2f fuel=%.1f" % (
        scene.phase, scene.result, sim.x, sim.touchdown_vx, sim.touchdown_vy,
        __import__("math").degrees(sim.touchdown_theta), sim.fuel))
    assert landed, "never touched down"
    assert scene.phase == "result" and scene.result[1], \
        "expected mission success, got %s" % (scene.result,)
    scene.draw(game.internal)
    save(game, "7_success", outdir)

    print("== ESC back to menu ==")
    fake.script_pressed = {"ESC"}
    fake.script_held = set()
    nxt = scene.update(dt, fake)
    assert nxt == "menu"
    fake.script_pressed = set()

    pygame.quit()
    print("ALL SMOKE TESTS PASSED")


if __name__ == "__main__":
    main()
