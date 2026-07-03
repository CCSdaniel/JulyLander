"""Procedural pixel-art world: 4 parallax layers of an Israeli desert at sunset.

Layers (closest to farthest):
    1. desert ground: sand, concrete launch pad + flashing light, flag, bushes
    2. far desert hills
    3. very far mountains
    4. evening sky with wind-driven clouds

All art is drawn with pygame primitives at the low internal resolution so it
keeps the chunky retro look after upscaling.
"""

import math
import random

import pygame

# ---------------------------------------------------------------------------
# palette
# ---------------------------------------------------------------------------
SKY_TOP = (40, 18, 66)
SKY_MID = (146, 52, 96)
SKY_LOW = (236, 116, 52)
SKY_HORIZON = (255, 190, 92)
SUN = (255, 232, 150)
MOUNTAIN = (74, 36, 84)
MOUNTAIN_LIT = (104, 52, 96)
HILL = (140, 74, 62)
HILL_LIT = (168, 96, 70)
SAND = (206, 142, 84)
SAND_DARK = (178, 116, 66)
SAND_LIGHT = (224, 164, 100)
PAD = (118, 118, 126)
PAD_DARK = (86, 86, 94)
BUSH = (96, 104, 52)
BUSH_DARK = (70, 78, 40)
FLAG_POLE = (180, 180, 190)
FLAG_CLOTH = (240, 240, 250)
FLAG_EMBLEM = (30, 80, 200)
ROCKET_BODY = (222, 222, 230)
ROCKET_SHADE = (168, 168, 186)
ROCKET_ACCENT = (200, 60, 40)
LEG = (90, 90, 104)
NOZZLE = (70, 70, 80)
CLOUD = (232, 170, 150)
CLOUD_DARK = (196, 128, 130)

PARALLAX_HILLS = 0.45
PARALLAX_MOUNTAINS = 0.22
PARALLAX_SKY = 0.06
CLOUD_WIND_FACTOR = 0.35   # px/s per m/s of wind


def dither_speckle(surf, rect, color, density, rng):
    for _ in range(int(rect.width * rect.height * density)):
        x = rng.randrange(rect.left, rect.right)
        y = rng.randrange(rect.top, rect.bottom)
        surf.set_at((x, y), color)


# ---------------------------------------------------------------------------
# static layer prerenders
# ---------------------------------------------------------------------------

def make_sky(w, h):
    surf = pygame.Surface((w, h))
    for y in range(h):
        f = y / max(1, h - 1)
        if f < 0.45:
            k = f / 0.45
            c = [SKY_TOP[i] + (SKY_MID[i] - SKY_TOP[i]) * k for i in range(3)]
        elif f < 0.8:
            k = (f - 0.45) / 0.35
            c = [SKY_MID[i] + (SKY_LOW[i] - SKY_MID[i]) * k for i in range(3)]
        else:
            k = (f - 0.8) / 0.2
            c = [SKY_LOW[i] + (SKY_HORIZON[i] - SKY_LOW[i]) * k for i in range(3)]
        pygame.draw.line(surf, tuple(int(v) for v in c), (0, y), (w, y))
    # banding dither for the retro gradient look
    rng = random.Random(3)
    for y in range(0, h, 2):
        for _ in range(w // 6):
            x = rng.randrange(w)
            c = surf.get_at((x, y))
            surf.set_at((x, y), (min(255, c.r + 8), min(255, c.g + 6), max(0, c.b - 4)))
    # setting sun near the horizon
    sun_x, sun_y, sun_r = int(w * 0.68), int(h * 0.82), 14
    pygame.draw.circle(surf, SUN, (sun_x, sun_y), sun_r)
    pygame.draw.circle(surf, (255, 244, 200), (sun_x, sun_y), sun_r - 4)
    for i, yy in enumerate(range(sun_y - sun_r, sun_y + sun_r, 4)):
        pygame.draw.line(surf, SKY_LOW, (sun_x - sun_r - 2, yy + 2), (sun_x + sun_r + 2, yy + 2))
    return surf


def _silhouette_strip(width, height, peaks, base_color, lit_color, seed):
    """A horizontally tiling mountain/hill silhouette strip."""
    surf = pygame.Surface((width, height), pygame.SRCALPHA)
    rng = random.Random(seed)
    # generate a wrapping height profile
    prof = [0.0] * width
    for (px, ph, pw) in peaks:
        for x in range(width):
            d = min(abs(x - px), width - abs(x - px))
            contrib = max(0.0, ph * (1.0 - (d / pw) ** 1.6))
            prof[x] = max(prof[x], contrib)
    for x in range(width):
        top = height - int(prof[x]) - 1
        pygame.draw.line(surf, base_color, (x, top), (x, height))
        if x > 0 and prof[x] > prof[x - 1] + 0.3:      # west-facing lit slope
            pygame.draw.line(surf, lit_color, (x, top), (x, min(height, top + 4)))
    # speckle texture
    for _ in range(width * 2):
        x = rng.randrange(width)
        y = rng.randrange(height)
        if surf.get_at((x, y)).a > 0:
            surf.set_at((x, y), lit_color if rng.random() < 0.4 else base_color)
    return surf


def make_mountains(width=1024, height=90):
    rng = random.Random(11)
    peaks = [(rng.randrange(width), rng.uniform(38, height - 6), rng.uniform(70, 150))
             for _ in range(9)]
    return _silhouette_strip(width, height, peaks, MOUNTAIN, MOUNTAIN_LIT, 11)


def make_hills(width=1024, height=56):
    rng = random.Random(23)
    peaks = [(rng.randrange(width), rng.uniform(16, height - 6), rng.uniform(90, 190))
             for _ in range(11)]
    surf = _silhouette_strip(width, height, peaks, HILL, HILL_LIT, 23)
    # a few sparse far bushes on the hills
    for _ in range(14):
        x = rng.randrange(width)
        y = height - rng.randrange(2, 12)
        pygame.draw.rect(surf, BUSH_DARK, (x, y, 2, 2))
    return surf


# ---------------------------------------------------------------------------
# rocket sprite
# ---------------------------------------------------------------------------

def make_rocket_sprite(ppm, height_m, diameter_m):
    """Upright hop-demonstrator with 3 legs, drawn at world scale (+margin)."""
    body_h = max(18, int(height_m * ppm))
    body_w = max(5, int(diameter_m * ppm) + 2)
    leg_span = body_w * 3
    w = leg_span + 4
    h = body_h + 3
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    cx = w // 2
    bx = cx - body_w // 2

    # legs (3: two side legs + one center-back leg)
    foot_y = h - 1
    hip_y = h - body_h // 3
    pygame.draw.line(surf, LEG, (bx, hip_y), (2, foot_y), 2)
    pygame.draw.line(surf, LEG, (bx + body_w - 1, hip_y), (w - 3, foot_y), 2)
    pygame.draw.line(surf, LEG, (cx, hip_y + 1), (cx, foot_y), 1)
    pygame.draw.line(surf, LEG, (0, foot_y), (4, foot_y), 2)
    pygame.draw.line(surf, LEG, (w - 5, foot_y), (w - 1, foot_y), 2)

    # body
    dome_h = max(3, body_h // 6)
    body_rect = pygame.Rect(bx, dome_h, body_w, body_h - dome_h - 2)
    pygame.draw.rect(surf, ROCKET_BODY, body_rect)
    pygame.draw.rect(surf, ROCKET_SHADE, (bx + body_w - 2, dome_h, 2, body_rect.height))
    # dome cap
    pygame.draw.ellipse(surf, ROCKET_BODY, (bx, 0, body_w, dome_h * 2))
    pygame.draw.ellipse(surf, ROCKET_SHADE, (bx + body_w // 2, 1, body_w // 2, dome_h))
    # accent stripes + tiny hatch
    pygame.draw.rect(surf, ROCKET_ACCENT, (bx, dome_h + 1, body_w, 2))
    pygame.draw.rect(surf, ROCKET_ACCENT, (bx, h - body_h // 4, body_w, 2))
    pygame.draw.rect(surf, (60, 70, 90), (cx - 1, dome_h + 4, 2, 2))

    # engine mount (nozzles are drawn separately so they can gimbal)
    pygame.draw.rect(surf, ROCKET_SHADE, (bx + 1, body_rect.bottom, body_w - 2, 2))
    return surf


# ---------------------------------------------------------------------------
# dynamic world
# ---------------------------------------------------------------------------

class Cloud:
    def __init__(self, x, y, size, rng):
        self.x = x
        self.y = y
        self.size = size
        self.blobs = [(rng.uniform(-1.0, 1.0) * size, rng.uniform(-0.25, 0.25) * size,
                       rng.uniform(0.35, 0.62) * size) for _ in range(5)]

    def draw(self, surf, ox, oy):
        for (bx, by, r) in self.blobs:
            rect = pygame.Rect(0, 0, int(r * 2.6), int(r * 1.1))
            rect.center = (int(self.x + bx + ox), int(self.y + by + oy))
            pygame.draw.ellipse(surf, CLOUD_DARK, rect.move(0, 1))
            pygame.draw.ellipse(surf, CLOUD, rect)


class World:
    """Owns the camera and draws the full parallax scene."""

    def __init__(self, cfg, view_w, view_h):
        self.cfg = cfg
        self.view_w = view_w
        self.view_h = view_h
        self.ppm = cfg.display.pixels_per_meter
        self.rng = random.Random()

        self.sky = make_sky(view_w, view_h + 40)
        self.mountains = make_mountains()
        self.hills = make_hills()
        self.rocket_sprite = make_rocket_sprite(
            self.ppm, cfg.rocket.height_m, cfg.rocket.diameter_m)

        # camera center in world meters
        self.min_cam_y = (view_h / 2 - 48) / self.ppm
        self.cam_x = 0.0
        self.cam_y = self.min_cam_y

        self.time = 0.0
        self.clouds = []
        self._cloud_spawn = 0.0
        for _ in range(6):
            self._spawn_cloud(anywhere=True)

        # fixed decoration positions (world meters, relative to pad at x=0)
        rng = random.Random(5)
        self.bushes = []
        for _ in range(26):
            bx = rng.uniform(-140, 140)
            if abs(bx) < 7:
                continue
            self.bushes.append((bx, rng.choice(("bush", "cactus", "rock"))))

    # -- camera -------------------------------------------------------------
    def update(self, dt, rocket_x, rocket_y, wind_speed):
        self.time += dt
        target_x = rocket_x
        target_y = max(self.min_cam_y, rocket_y + 2.0)
        self.cam_x += (target_x - self.cam_x) * min(1.0, dt * 6.0)
        self.cam_y += (target_y - self.cam_y) * min(1.0, dt * 6.0)

        # clouds drift with the wind; remove at screen edges, respawn
        speed = wind_speed * CLOUD_WIND_FACTOR
        for c in self.clouds:
            c.x += speed * dt
        margin = 60
        self.clouds = [c for c in self.clouds if -margin < c.x < self.view_w + margin]
        self._cloud_spawn -= dt
        if len(self.clouds) < 7 and self._cloud_spawn <= 0.0:
            self._spawn_cloud(from_edge=-1 if speed > 0 else 1)
            self._cloud_spawn = self.rng.uniform(3.0, 8.0)

    def _spawn_cloud(self, anywhere=False, from_edge=0):
        rng = self.rng
        size = rng.uniform(10, 22)
        y = rng.uniform(14, self.view_h * 0.45)
        if anywhere or from_edge == 0:
            x = rng.uniform(0, self.view_w)
        elif from_edge < 0:
            x = -40
        else:
            x = self.view_w + 40
        self.clouds.append(Cloud(x, y, size, rng))

    # -- projection helpers ---------------------------------------------------
    def to_screen(self, wx, wy):
        sx = self.view_w / 2 + (wx - self.cam_x) * self.ppm
        sy = self.view_h / 2 + (self.cam_y - wy) * self.ppm
        return int(sx), int(sy)

    def ground_y(self, factor=1.0):
        return int(self.view_h / 2 + (self.cam_y * factor) * self.ppm)

    # -- drawing --------------------------------------------------------------
    def draw_background(self, surf, wind_speed, rocket_altitude=0.0):
        # 4. sky (slight vertical parallax)
        sky_off = int(min(38, self.cam_y * PARALLAX_SKY * self.ppm))
        surf.blit(self.sky, (0, 0), pygame.Rect(0, 40 - sky_off, self.view_w, self.view_h))
        cloud_oy = int(self.cam_y * PARALLAX_SKY * self.ppm * 0.6)
        for c in self.clouds:
            c.draw(surf, 0, cloud_oy - 6)
        self._draw_altitude_darkening(surf, rocket_altitude)

        # 3. very far mountains
        self._draw_strip(surf, self.mountains, PARALLAX_MOUNTAINS)
        # 2. far hills
        self._draw_strip(surf, self.hills, PARALLAX_HILLS)
        # 1. ground
        self._draw_ground(surf, wind_speed)

    def _draw_altitude_darkening(self, surf, rocket_altitude):
        """Fade the upper atmosphere toward night once the mission target is crossed."""
        target = self.cfg.mission.target_altitude_m
        if rocket_altitude <= target:
            return
        darkness = min(1.0, (rocket_altitude - target) / (target * 2.2))
        if darkness <= 0.0:
            return
        overlay = pygame.Surface((self.view_w, self.view_h), pygame.SRCALPHA)
        for y in range(self.view_h):
            # Stronger at the top, softer near the horizon.
            vertical = 1.0 - y / max(1, self.view_h - 1)
            alpha = int((24 + 118 * vertical) * darkness)
            color = (4, 7, 24, alpha)
            pygame.draw.line(overlay, color, (0, y), (self.view_w, y))
        surf.blit(overlay, (0, 0))

    def _draw_strip(self, surf, strip, factor):
        base_y = self.ground_y(factor)
        top = base_y - strip.get_height()
        if top > self.view_h:
            return
        w = strip.get_width()
        off = int(-self.cam_x * factor * self.ppm) % w
        x = off - w
        while x < self.view_w:
            surf.blit(strip, (x, top))
            x += w
        # fill below the strip with its base color down to the real ground
        gy = self.ground_y(1.0)
        if base_y < gy and base_y < self.view_h:
            color = MOUNTAIN if strip is self.mountains else HILL
            pygame.draw.rect(surf, color,
                             (0, base_y, self.view_w, min(gy, self.view_h) - base_y))

    def _draw_ground(self, surf, wind_speed):
        gy = self.ground_y(1.0)
        if gy < self.view_h:
            pygame.draw.rect(surf, SAND, (0, gy, self.view_w, self.view_h - gy))
            pygame.draw.line(surf, SAND_LIGHT, (0, gy), (self.view_w, gy))
            # stable pseudo-random speckles anchored to world x
            base = int(self.cam_x * self.ppm)
            for i in range(90):
                hx = (i * 97 + 13) % (self.view_w * 3) - self.view_w
                sx = (hx - base % (self.view_w * 3)) % (self.view_w * 3) - self.view_w // 2
                if 0 <= sx < self.view_w:
                    sy = gy + 3 + ((i * 53) % max(1, self.view_h - gy - 4))
                    if sy < self.view_h:
                        surf.set_at((int(sx), int(sy)), SAND_DARK)

        # launch pad (world x = 0)
        self._draw_pad(surf, gy)
        # flag next to the pad
        self._draw_flag(surf, gy, wind_speed)
        # bushes / cacti / rocks
        for (bx, kind) in self.bushes:
            sx, _ = self.to_screen(bx, 0)
            if -8 <= sx <= self.view_w + 8 and gy < self.view_h + 8:
                self._draw_bush(surf, sx, gy, kind)

    def _draw_pad(self, surf, gy):
        half_w_px = int(self.cfg.mission.launchpad_half_width_m * self.ppm)
        cx, _ = self.to_screen(0, 0)
        rect = pygame.Rect(cx - half_w_px, gy - 3, half_w_px * 2, 4)
        pygame.draw.rect(surf, PAD, rect)
        pygame.draw.rect(surf, PAD_DARK, (rect.left, gy - 1, rect.width, 2))
        for x in range(rect.left + 3, rect.right - 2, 6):
            pygame.draw.line(surf, PAD_DARK, (x, rect.top), (x, rect.top + 1))
        # flashing red light on a small pole at the pad edge
        lx = rect.right + 3
        pygame.draw.line(surf, PAD_DARK, (lx, gy - 3), (lx, gy - 9), 1)
        if int(self.time * 2.5) % 2 == 0:
            pygame.draw.rect(surf, (255, 40, 30), (lx - 1, gy - 12, 3, 3))
            pygame.draw.rect(surf, (255, 140, 120), (lx, gy - 11, 1, 1))
        else:
            pygame.draw.rect(surf, (110, 30, 26), (lx - 1, gy - 12, 3, 3))

    def _draw_flag(self, surf, gy, wind_speed):
        cx, _ = self.to_screen(-self.cfg.mission.launchpad_half_width_m - 2.0, 0)
        pole_top = gy - 26
        pygame.draw.line(surf, FLAG_POLE, (cx, gy), (cx, pole_top), 1)
        # Flag cloth: a small mass-spring-looking strip.  The leading edge is
        # pinned to the pole; folds travel downwind, sag under low wind, and the
        # trailing edge curls instead of moving as one sinusoidal ribbon.
        strength = max(-1.0, min(1.0, wind_speed / self.cfg.environment.wind_max_m_s))
        direction = 1 if wind_speed >= 0 else -1
        wind_abs = abs(strength)
        span = 6 + int(10 * min(1.0, wind_abs + 0.25))
        height = 7
        phase = self.time * (2.6 + 7.2 * wind_abs)
        pts_top = [(cx, pole_top)]
        pts_mid = [(cx, pole_top + height * 0.5)]
        pts_bot = [(cx, pole_top + height)]

        for i in range(1, span + 1):
            k = i / span
            # travelling folds with a weak second harmonic and a gust term
            fold = math.sin(phase - i * (1.05 + 0.35 * wind_abs))
            fold += 0.45 * math.sin(phase * 0.62 - i * 1.9 + 1.4)
            gust = 0.45 + 0.55 * math.sin(self.time * 1.1 + i * 0.37) ** 2
            amp = (0.4 + 2.5 * wind_abs) * k * gust
            sag = (1.0 - wind_abs) * 4.5 * (k ** 1.5)
            curl = (1.0 - wind_abs) * math.sin(k * math.pi) * 2.0
            x = cx + direction * (i - curl)
            mid_y = pole_top + height * 0.5 + fold * amp + sag
            edge_twist = (0.35 + 0.8 * k) * math.sin(phase * 1.3 - i * 1.45)
            pts_mid.append((x, mid_y))
            pts_top.append((x, mid_y - height * 0.5 + edge_twist))
            pts_bot.append((x, mid_y + height * 0.5 - edge_twist * 0.6 + k * 0.7))

        for i in range(span):
            fold_lit = math.sin(phase - (i + 0.5) * 1.15)
            shade = 18 if fold_lit > 0 else -22
            color = tuple(max(0, min(255, c + shade)) for c in FLAG_CLOTH)
            pygame.draw.polygon(surf, color, [pts_top[i], pts_top[i + 1], pts_mid[i + 1], pts_mid[i]])
            pygame.draw.polygon(surf, tuple(max(0, c - 26) for c in color),
                                [pts_mid[i], pts_mid[i + 1], pts_bot[i + 1], pts_bot[i]])

        stripe = max(2, span // 3)
        pygame.draw.line(surf, FLAG_EMBLEM, pts_mid[stripe], pts_mid[min(span, stripe + 3)], 2)
        pygame.draw.line(surf, FLAG_EMBLEM, pts_mid[max(1, span - stripe - 2)],
                         pts_mid[max(1, span - stripe + 1)], 1)

    @staticmethod
    def _draw_bush(surf, sx, gy, kind):
        if kind == "cactus":
            pygame.draw.rect(surf, BUSH, (sx, gy - 7, 2, 7))
            pygame.draw.rect(surf, BUSH_DARK, (sx - 2, gy - 5, 2, 1))
            pygame.draw.rect(surf, BUSH_DARK, (sx - 2, gy - 6, 1, 2))
            pygame.draw.rect(surf, BUSH_DARK, (sx + 2, gy - 4, 2, 1))
        elif kind == "rock":
            pygame.draw.rect(surf, SAND_DARK, (sx - 2, gy - 2, 4, 2))
            pygame.draw.rect(surf, PAD_DARK, (sx - 1, gy - 3, 2, 1))
        else:
            pygame.draw.rect(surf, BUSH_DARK, (sx - 2, gy - 3, 5, 3))
            pygame.draw.rect(surf, BUSH, (sx - 1, gy - 4, 3, 3))

    # -- rocket & effects -----------------------------------------------------
    def draw_target_line(self, surf, altitude_m, reached):
        _, sy = self.to_screen(0, altitude_m)
        if -4 <= sy <= self.view_h + 4:
            color = (70, 230, 90) if reached else (150, 150, 150)
            for x in range(0, self.view_w, 10):
                pygame.draw.line(surf, color, (x, sy), (x + 5, sy), 1)

    def draw_rocket(self, surf, sim, plume_flicker):
        # plume first (behind the rocket)
        if sim.engines_on:
            self._draw_plume(surf, sim, plume_flicker)
        sprite = self.rocket_sprite
        angle_deg = -math.degrees(sim.theta)     # pygame rotates CCW; theta is CW
        sx, sy = self.to_screen(sim.x, sim.y)    # screen position of the COM
        # pivot point inside the unrotated sprite = the COM
        w, h = sprite.get_size()
        pivot = pygame.math.Vector2(w / 2, h - sim.com_from_base * self.ppm)
        offset_center_to_pivot = pivot - pygame.math.Vector2(w / 2, h / 2)
        rotated_offset = offset_center_to_pivot.rotate(-angle_deg)
        rotated = pygame.transform.rotate(sprite, angle_deg)
        rect = rotated.get_rect(center=(sx - rotated_offset.x, sy - rotated_offset.y))
        surf.blit(rotated, rect)

    def _draw_plume(self, surf, sim, flicker):
        thrust_frac = sim.throttle
        length_m = 1.2 + 2.6 * thrust_frac + flicker * 0.5
        width_m = 0.5 + 0.45 * thrust_frac

        base_x, base_y = sim.base_pos
        # perpendicular (rightward) direction of the tilted body in world coords
        perp_x, perp_y = math.cos(sim.theta), -math.sin(sim.theta)
        for side in (-1, 1):
            off = side * sim.cfg.rocket.diameter_m * 0.28
            bx = base_x + perp_x * off
            by = base_y + perp_y * off
            # plume goes opposite the thrust direction
            ang = sim.theta - sim.gimbal
            dx = math.sin(ang) * -1.0
            dy = math.cos(ang) * -1.0
            tipx = bx + dx * length_m
            tipy = by + dy * length_m
            px = -dy
            py = dx
            p0 = self.to_screen(bx + px * width_m / 2, by + py * width_m / 2)
            p1 = self.to_screen(bx - px * width_m / 2, by - py * width_m / 2)
            p2 = self.to_screen(tipx, tipy)
            pygame.draw.polygon(surf, (255, 170, 40), [p0, p1, p2])
            m0 = self.to_screen(bx + px * width_m / 4, by + py * width_m / 4)
            m1 = self.to_screen(bx - px * width_m / 4, by - py * width_m / 4)
            m2 = self.to_screen(bx + dx * length_m * 0.65, by + dy * length_m * 0.65)
            pygame.draw.polygon(surf, (255, 240, 160), [m0, m1, m2])
            core = self.to_screen(bx + dx * length_m * 0.22, by + dy * length_m * 0.22)
            pygame.draw.circle(surf, (210, 240, 255), core, max(1, int(width_m * self.ppm * 0.2)))
