"""Right-side HUD panel: live telemetry + rocket cross-section illustration.

Occupies the configured fraction (15%) of the screen width.  Shows:
time from launch, altitude, fuel mass, oxidizer mass, wind, horizontal
distance from the pad, velocity - plus a schematic cross-section with one
fuel tank, three oxidizer tanks and the two gimbaling engines, all matching
the live flight status.
"""

import math

import pygame

PANEL_BG = (16, 14, 30)
PANEL_EDGE = (90, 80, 140)
TEXT = (216, 214, 240)
TEXT_DIM = (140, 138, 170)
VALUE = (120, 240, 140)
WARN = (250, 90, 70)
FUEL_COLOR = (240, 170, 50)
OX_COLOR = (90, 170, 250)
TANK_EDGE = (170, 170, 195)
BODY_EDGE = (205, 205, 220)
ENGINE_COLOR = (120, 120, 140)
FLAME = (255, 170, 40)


class Hud:
    def __init__(self, cfg, panel_rect, font, font_small):
        self.cfg = cfg
        self.rect = panel_rect
        self.font = font
        self.font_small = font_small

    def draw(self, surf, sim, wind_speed, reached_target):
        r = self.rect
        pygame.draw.rect(surf, PANEL_BG, r)
        pygame.draw.line(surf, PANEL_EDGE, (r.left, r.top), (r.left, r.bottom), 1)

        x = r.left + 4
        y = r.top + 4
        title = self.font.render("TELEMETRY", False, PANEL_EDGE)
        surf.blit(title, (x, y))
        y += title.get_height() + 3

        wind_dir = "->" if wind_speed >= 0 else "<-"
        vx, vy = sim.vx, sim.vy
        rows = [
            ("T+", "%05.1f s" % sim.flight_time if sim.launched else "--.- s", False),
            ("ALT", "%5.1f m" % sim.altitude, False),
            ("FUEL", "%5.1f kg" % sim.fuel, sim.fuel < sim.fuel0 * 0.2),
            ("OXID", "%5.1f kg" % sim.oxidizer, sim.oxidizer < sim.oxidizer0 * 0.2),
            ("WIND", "%4.1f %s" % (abs(wind_speed), wind_dir), False),
            ("DIST", "%+5.1f m" % sim.x, False),
            ("VEL", "%4.1f m/s" % sim.speed, abs(vy) > self.cfg.mission.max_landing_speed_m_s
             and sim.altitude < 15),
            ("VSPD", "%+4.1f" % vy, False),
            ("TILT", "%+4.1f\xb0" % math.degrees(sim.theta),
             abs(math.degrees(sim.theta)) > self.cfg.mission.max_landing_tilt_deg),
            ("TVC", "%+4.1f\xb0" % math.degrees(sim.gimbal), False),
            ("THR", "%3.0f %%" % (self._thrust_pct(sim)), False),
        ]
        for label, value, warn in rows:
            lab = self.font_small.render(label, False, TEXT_DIM)
            val = self.font_small.render(value, False, WARN if warn else VALUE)
            surf.blit(lab, (x, y))
            surf.blit(val, (r.right - val.get_width() - 4, y))
            y += lab.get_height() + 1

        y += 3
        goal = self.font_small.render(
            "TARGET %dm %s" % (self.cfg.mission.target_altitude_m,
                               "OK!" if reached_target else ""),
            False, (70, 230, 90) if reached_target else TEXT_DIM)
        surf.blit(goal, (x, y))
        y += goal.get_height() + 4

        self._draw_cross_section(surf, sim, x, y)

    def _thrust_pct(self, sim):
        if not sim.engines_on:
            return 0.0
        t = sim.thrust_per_engine()
        return t / sim.max_thrust * 100.0

    # -- rocket schematic ------------------------------------------------------
    def _draw_cross_section(self, surf, sim, x, y):
        r = self.rect
        avail_h = r.bottom - y - 6
        body_w = min(30, r.width - 26)
        body_h = min(avail_h - 14, 108)
        if body_h < 40:
            return
        bx = r.left + (r.width - body_w) // 2
        by = y

        # body outline + nose dome
        pygame.draw.rect(surf, BODY_EDGE, (bx, by + 6, body_w, body_h - 6), 1)
        pygame.draw.arc(surf, BODY_EDGE, (bx, by, body_w, 14), 0, math.pi, 1)

        inner_x = bx + 2
        inner_w = body_w - 4

        # --- 3 oxidizer tanks (upper section, side by side) ---
        ox_frac = sim.oxidizer / sim.oxidizer0 if sim.oxidizer0 else 0.0
        tank_h = int(body_h * 0.34)
        tank_top = by + 10
        tw = (inner_w - 4) // 3
        for i in range(3):
            tx = inner_x + 1 + i * (tw + 1)
            pygame.draw.rect(surf, TANK_EDGE, (tx, tank_top, tw, tank_h), 1)
            fill_h = int((tank_h - 2) * ox_frac)
            if fill_h > 0:
                pygame.draw.rect(surf, OX_COLOR,
                                 (tx + 1, tank_top + 1 + (tank_h - 2 - fill_h), tw - 2, fill_h))
        lab = self.font_small.render("OX", False, OX_COLOR)
        surf.blit(lab, (bx + body_w + 3, tank_top + tank_h // 2 - 4))

        # --- 1 fuel tank (below oxidizer) ---
        fuel_frac = sim.fuel / sim.fuel0 if sim.fuel0 else 0.0
        f_top = tank_top + tank_h + 3
        f_h = int(body_h * 0.24)
        pygame.draw.rect(surf, TANK_EDGE, (inner_x + 2, f_top, inner_w - 4, f_h), 1)
        fill_h = int((f_h - 2) * fuel_frac)
        if fill_h > 0:
            pygame.draw.rect(surf, FUEL_COLOR,
                             (inner_x + 3, f_top + 1 + (f_h - 2 - fill_h), inner_w - 6, fill_h))
        lab = self.font_small.render("FU", False, FUEL_COLOR)
        surf.blit(lab, (bx + body_w + 3, f_top + f_h // 2 - 4))

        # --- 2 gimbaling engines at the base ---
        base_y = by + body_h
        gim = sim.gimbal          # + = nozzles tilted right
        for side in (-1, 1):
            ex = bx + body_w // 2 + side * body_w // 4
            self._draw_engine(surf, ex, base_y, gim, sim.engines_on, sim.throttle)

    def _draw_engine(self, surf, ex, ey, gimbal, on, throttle):
        length = 8
        dx = math.sin(gimbal) * length
        dy = math.cos(gimbal) * length
        tip = (ex + dx, ey + dy)
        left = (ex - 3, ey)
        right = (ex + 3, ey)
        pygame.draw.polygon(surf, ENGINE_COLOR,
                            [left, right, (tip[0] + 2, tip[1]), (tip[0] - 2, tip[1])])
        pygame.draw.line(surf, BODY_EDGE, left, (tip[0] - 2, tip[1]), 1)
        pygame.draw.line(surf, BODY_EDGE, right, (tip[0] + 2, tip[1]), 1)
        if on:
            flame_len = 3 + int(5 * throttle)
            fx = ex + math.sin(gimbal) * (length + flame_len)
            fy = ey + math.cos(gimbal) * (length + flame_len)
            pygame.draw.polygon(surf, FLAME,
                                [(tip[0] - 2, tip[1]), (tip[0] + 2, tip[1]), (fx, fy)])
