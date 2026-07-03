"""Gameplay: launch, climb to the target altitude, come back and land softly.

Round flow:  READY (on pad)  ->  FLIGHT  ->  TIPPING/EXPLODING/RESULT  ->
auto-restart after a delay.  ESC returns to the menu at any moment.
"""

import math
import random

import pygame

from ..physics import RocketSim, Wind
from ..world import World
from ..hud import Hud

BANNER_GOOD = (110, 245, 130)
BANNER_BAD = (255, 90, 70)
BANNER_INFO = (255, 220, 120)
TEXT_DIM = (200, 196, 226)


class Particle:
    __slots__ = ("x", "y", "vx", "vy", "life", "t", "color", "size", "kind")

    def __init__(self, x, y, vx, vy, life, color, size, kind="spark"):
        self.x, self.y = x, y
        self.vx, self.vy = vx, vy
        self.life = life
        self.t = 0.0
        self.color = color
        self.size = size
        self.kind = kind


class GameplayScene:
    def __init__(self, game):
        self.game = game
        cfg = game.cfg
        iw, ih = game.internal.get_size()
        self.hud_w = int(iw * cfg.display.hud_width_fraction)
        self.view_w = iw - self.hud_w
        self.view_h = ih
        self.playfield = pygame.Surface((self.view_w, self.view_h))
        self.hud = Hud(cfg, pygame.Rect(iw - self.hud_w, 0, self.hud_w, ih),
                       game.font, game.font_small)
        self.world = World(cfg, self.view_w, self.view_h)
        self.new_round()

    # ------------------------------------------------------------------
    def new_round(self):
        cfg = self.game.cfg
        self.wind = Wind(cfg.environment.wind_max_m_s)
        self.sim = RocketSim(cfg, self.wind)
        self.phase = "ready"          # ready | flight | tipping | boom | result
        self.result = None            # (text, good)
        self.reached_target = False
        self.restart_timer = 0.0
        self.tip_dir = 1
        self.tip_angle = 0.0
        self.particles = []
        self.flash = 0.0
        self.shake = 0.0
        self.rocket_visible = True
        self.time = 0.0
        self.lowfuel_warned = False
        self.left_ground = False
        self.game.audio.stop_engine()
        self.world.cam_x = 0.0
        self.world.cam_y = self.world.min_cam_y

    # ------------------------------------------------------------------
    def update(self, dt, inputs):
        self.time += dt
        cfg = self.game.cfg
        sim = self.sim
        audio = self.game.audio

        if inputs.pressed("ESC"):
            audio.stop_engine()
            return "menu"

        self.wind.update(dt)

        if self.phase in ("ready", "flight"):
            # -- controls -------------------------------------------------
            if inputs.pressed("Fire"):
                if sim.engines_on:
                    sim.shutdown()
                    audio.stop_engine()
                    audio.play("cutoff")
                elif sim.ignite():
                    audio.play("ignition")
                    audio.start_engine()
                    if self.phase == "ready":
                        self.phase = "flight"
            if inputs.pressed("Abort") and self.phase == "flight":
                self._explode("FLIGHT ABORTED!")
                return None

            gdir = (1 if inputs.held("Right") else 0) - (1 if inputs.held("Left") else 0)
            tdir = (1 if inputs.held("Up") else 0) - (1 if inputs.held("Down") else 0)
            sim.steer(gdir, tdir, dt)

            # -- physics (substeps for stability) --------------------------
            steps = 4
            for _ in range(steps):
                sim.step(dt / steps)
            audio.set_engine_level(sim.throttle if sim.engines_on else 0.0)
            if not sim.engines_on:
                audio.stop_engine()

            # -- events ----------------------------------------------------
            if not self.reached_target and sim.altitude >= cfg.mission.target_altitude_m:
                self.reached_target = True
                audio.play("target_reached")
            if sim.out_of_fuel and not self.lowfuel_warned and self.phase == "flight":
                self.lowfuel_warned = True
                audio.play("lowfuel")

            if self.phase == "flight" and not sim.on_ground:
                self.left_ground = True
            if self.phase == "flight" and sim.on_ground and self.left_ground \
                    and sim.flight_time > cfg.mission.grace_period_s:
                self._evaluate_touchdown()

        elif self.phase == "tipping":
            rate = math.radians(90.0)
            self.tip_angle += rate * dt * (0.4 + self.tip_angle * 1.6)
            self.sim.theta = self.tip_dir * min(math.pi / 2, abs(self.tip_angle) + abs(self._tip_start))
            # keep the pivot on the ground while falling over
            self.sim.y = math.cos(self.sim.theta) * self.sim.com_from_base
            if abs(self.sim.theta) >= math.pi / 2 - 0.05:
                self._explode("TIPPED OVER!")

        elif self.phase in ("boom", "result"):
            self.restart_timer -= dt
            if self.restart_timer <= 0:
                self.new_round()
                return None

        # -- effects -------------------------------------------------------
        self._update_particles(dt)
        self.flash = max(0.0, self.flash - dt * 3.0)
        self.shake = max(0.0, self.shake - dt * 8.0)

        rx, ry = (sim.x, sim.altitude) if self.rocket_visible else (sim.x, 0.0)
        self.world.update(dt, rx, ry, self.wind.speed)
        return None

    # ------------------------------------------------------------------
    def _evaluate_touchdown(self):
        cfg = self.game.cfg
        sim = self.sim
        audio = self.game.audio
        vy = abs(sim.touchdown_vy)
        vx = abs(sim.touchdown_vx)
        tilt = abs(math.degrees(sim.touchdown_theta))
        on_pad = abs(sim.x) <= cfg.mission.launchpad_half_width_m

        sim.shutdown()
        audio.stop_engine()

        if vy > cfg.mission.max_landing_speed_m_s * 2.5 or sim.out_of_fuel and vy > 6.0:
            self._explode("CRASHED! TOO FAST (%.1f m/s)" % vy)
            return
        if vy > cfg.mission.max_landing_speed_m_s or vx > cfg.mission.max_landing_horizontal_speed_m_s:
            self._explode("HARD TOUCHDOWN! (%.1f m/s)" % max(vy, vx))
            return
        if tilt > cfg.mission.max_landing_tilt_deg:
            audio.play("touchdown")
            self.phase = "tipping"
            self.tip_dir = 1 if sim.theta >= 0 else -1
            self._tip_start = abs(sim.theta)
            self.tip_angle = 0.0
            return

        audio.play("touchdown")
        if not on_pad:
            self._finish("MISSED THE LAUNCHPAD!", good=False)
        elif not self.reached_target:
            self._finish("TARGET ALTITUDE NOT REACHED!", good=False)
        else:
            self._finish("MISSION SUCCESS! SOFT LANDING!", good=True)

    def _finish(self, text, good):
        self.phase = "result"
        self.result = (text, good)
        self.restart_timer = self.game.cfg.mission.round_restart_delay_s
        self.game.audio.play("success" if good else "failure")

    def _explode(self, text):
        sim = self.sim
        self.game.audio.stop_engine()
        self.game.audio.play("explosion")
        self.rocket_visible = False
        self.phase = "boom"
        self.result = (text, False)
        self.restart_timer = self.game.cfg.mission.round_restart_delay_s + 1.0
        self.flash = 0.85
        self.shake = 8.0
        cx, cy = sim.x, max(0.3, sim.altitude + 1.0)
        rng = random.Random()
        # Core fireball: dense overlapping blobs that expand and cool.
        for _ in range(76):
            ang = rng.uniform(0, math.tau)
            spd = rng.uniform(0.8, 10.5)
            color = rng.choice([(255, 236, 154), (255, 190, 68),
                                (255, 120, 34), (210, 58, 18)])
            self.particles.append(Particle(
                cx + rng.uniform(-0.5, 0.5), cy + rng.uniform(-0.3, 0.5),
                math.cos(ang) * spd, abs(math.sin(ang)) * spd * 0.65 + rng.uniform(0, 2),
                rng.uniform(0.65, 1.35), color, rng.uniform(8.0, 22.0), "fire"))

        # Rolling smoke lifted by the hot plume and blown downwind.
        for _ in range(52):
            ang = rng.uniform(0, math.tau)
            spd = rng.uniform(0.4, 5.0)
            gray = rng.randrange(58, 112)
            self.particles.append(Particle(
                cx + rng.uniform(-0.8, 0.8), cy + rng.uniform(-0.2, 0.6),
                math.cos(ang) * spd, abs(math.sin(ang)) * spd * 0.4 + rng.uniform(0.6, 2.8),
                rng.uniform(1.5, 3.4), (gray, gray - 8, gray - 18),
                rng.uniform(12.0, 30.0), "smoke"))

        # Hot fragments and sparks.
        for _ in range(40):
            ang = rng.uniform(0, math.tau)
            spd = rng.uniform(6.0, 28.0)
            self.particles.append(Particle(
                cx, cy, math.cos(ang) * spd, math.sin(ang) * spd * 0.75 + rng.uniform(1.5, 8.0),
                rng.uniform(0.35, 1.4), rng.choice([(255, 236, 130), (255, 156, 42), (180, 70, 28)]),
                rng.choice((1, 1, 2)), "spark"))
        # delayed failure jingle after the blast
        self._failure_jingle_timer = 1.2

    def _update_particles(self, dt):
        g = self.game.cfg.environment.gravity_m_s2
        alive = []
        for p in self.particles:
            p.t += dt
            if p.t < p.life:
                if p.kind == "smoke":
                    p.vx *= max(0.0, 1.0 - dt * 0.7)
                    p.vy += dt * 0.7
                    wind_factor = 0.55
                elif p.kind == "fire":
                    p.vx *= max(0.0, 1.0 - dt * 1.8)
                    p.vy -= g * dt * 0.15
                    wind_factor = 0.28
                else:
                    p.vy -= g * dt * 0.9
                    wind_factor = 0.18
                p.x += (p.vx + self.wind.speed * wind_factor) * dt
                p.y += p.vy * dt
                if p.y < 0.05:
                    p.y = 0.05
                    p.vy = abs(p.vy) * 0.3
                    p.vx *= 0.7
                alive.append(p)
        self.particles = alive
        if self.phase == "boom" and getattr(self, "_failure_jingle_timer", 0) > 0:
            self._failure_jingle_timer -= dt
            if self._failure_jingle_timer <= 0:
                self.game.audio.play("failure")

    # ------------------------------------------------------------------
    def draw(self, surf):
        cfg = self.game.cfg
        pf = self.playfield
        self.world.draw_background(pf, self.wind.speed, self.sim.altitude)
        self.world.draw_target_line(pf, cfg.mission.target_altitude_m, self.reached_target)
        if self.rocket_visible:
            flicker = random.uniform(-0.5, 0.5)
            self.world.draw_rocket(pf, self.sim, flicker)
        self._draw_particles(pf)

        if self.flash > 0:
            overlay = pygame.Surface(pf.get_size(), pygame.SRCALPHA)
            overlay.fill((255, 228, 178, int(90 * self.flash)))
            pf.blit(overlay, (0, 0))

        self._draw_messages(pf)

        ox = oy = 0
        if self.shake > 0:
            ox = random.randint(-int(self.shake), int(self.shake))
            oy = random.randint(-int(self.shake), int(self.shake))
        surf.fill((0, 0, 0))
        surf.blit(pf, (ox, oy))
        self.hud.draw(surf, self.sim, self.wind.speed, self.reached_target)

    def _draw_particles(self, pf):
        blobs = pygame.Surface(pf.get_size(), pygame.SRCALPHA)
        # Smoke first, then flame, then sparks so the fireball stays visible.
        ordered = sorted(self.particles, key=lambda p: {"smoke": 0, "fire": 1}.get(p.kind, 2))
        for p in ordered:
            sx, sy = self.world.to_screen(p.x, p.y)
            fade = 1.0 - p.t / p.life
            if p.kind == "fire":
                radius = int(p.size * (0.7 + 1.55 * p.t / p.life))
                alpha = int(220 * max(0.0, fade))
                pygame.draw.circle(blobs, (*p.color, alpha), (sx, sy), max(1, radius))
                if fade > 0.45:
                    pygame.draw.circle(blobs, (255, 245, 188, int(alpha * 0.45)),
                                       (sx - 1, sy - 1), max(1, radius // 2))
            elif p.kind == "smoke":
                radius = int(p.size * (0.65 + 1.35 * p.t / p.life))
                alpha = int(82 * max(0.0, fade))
                pygame.draw.circle(blobs, (*p.color, alpha), (sx, sy), max(2, radius))
            elif fade > 0.08:
                ex = sx - int(p.vx * 0.08)
                ey = sy + int(p.vy * 0.08)
                pygame.draw.line(pf, p.color, (sx, sy), (ex, ey), p.size)
        pf.blit(blobs, (0, 0))

    def _draw_messages(self, pf):
        game = self.game
        vw = self.view_w
        if self.phase == "ready":
            if int(self.time * 2) % 2 == 0:
                msg = game.font.render("PRESS FIRE TO LAUNCH!", False, BANNER_INFO)
                self._banner(pf, msg, 40)
            hint = game.font_small.render(
                "LEFT/RIGHT: TVC   UP/DOWN: THRUST   FIRE: IGNITE/CUT   ESC: MENU",
                False, TEXT_DIM)
            pf.blit(hint, ((vw - hint.get_width()) // 2, self.view_h - 12))
        elif self.phase in ("boom", "result") and self.result:
            text, good = self.result
            msg = game.font_big.render(text, False, BANNER_GOOD if good else BANNER_BAD)
            if msg.get_width() > vw - 8:
                msg = game.font.render(text, False, BANNER_GOOD if good else BANNER_BAD)
            self._banner(pf, msg, 50)
            sub = game.font.render(
                "NEXT ROUND IN %d..." % max(1, math.ceil(self.restart_timer)),
                False, TEXT_DIM)
            self._banner(pf, sub, 50 + msg.get_height() + 6)
        elif self.phase == "flight" and self.sim.out_of_fuel:
            if int(self.time * 3) % 2 == 0:
                msg = game.font.render("OUT OF FUEL!", False, BANNER_BAD)
                self._banner(pf, msg, 40)

    def _banner(self, pf, msg, y):
        x = (self.view_w - msg.get_width()) // 2
        box = pygame.Surface((msg.get_width() + 8, msg.get_height() + 4), pygame.SRCALPHA)
        box.fill((10, 8, 20, 160))
        pf.blit(box, (x - 4, y - 2))
        pf.blit(msg, (x, y))
