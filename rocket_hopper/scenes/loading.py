"""Loading screen: 90s style pixel-art title image + a real progress bar.

The waitbar advances as actual work is done (sound synthesis, art prerender),
one task per frame, so the screen keeps animating while loading.
"""

import os

import pygame

from ..config import ASSETS_DIR
from .. import audio

BAR_BG = (30, 20, 40)
BAR_EDGE = (240, 220, 180)
BAR_FILL = (240, 120, 40)
BAR_FILL2 = (255, 200, 80)


class LoadingScene:
    def __init__(self, game):
        self.game = game
        self.done_loading = False
        self.hold_timer = 0.8
        self.progress = 0.0        # actual work done
        self.shown = 0.0           # displayed bar, paced for the retro feel
        self.tasks = []
        self._build_tasks()
        self.total = len(self.tasks)
        self.image = None
        self._load_image()
        self.music_started = False

    def _load_image(self):
        path = os.path.join(ASSETS_DIR, "loading_screen.png")
        try:
            img = pygame.image.load(path).convert()
            iw, ih = self.game.internal.get_size()
            self.image = pygame.transform.scale(img, (iw, ih))
        except (pygame.error, FileNotFoundError):
            self.image = None

    def _build_tasks(self):
        gm = self.game

        def make_sound_task(name, builder):
            def run():
                gm.audio.add(name, builder())
            return run

        # theme first so music can start while the rest loads
        builders = sorted(audio.BUILDERS, key=lambda nb: 0 if nb[0] == "theme" else 1)
        for name, builder in builders:
            self.tasks.append(("SYNTH " + name.upper(), make_sound_task(name, builder)))

        def prerender():
            gm.prerender_world_layers()
        self.tasks.append(("PAINTING DESERT", prerender))

    # ------------------------------------------------------------------
    def update(self, dt, inputs):
        if self.tasks:
            label, task = self.tasks.pop(0)
            task()
            self.progress = 1.0 - len(self.tasks) / self.total
            if not self.music_started and "theme" in self.game.audio.sounds:
                self.game.audio.play_music("theme")
                self.music_started = True

        # the displayed bar is paced so the loader is enjoyed 90s-style even
        # when the actual work finishes quickly
        self.shown = min(self.progress, self.shown + dt / 3.5)
        if self.shown < 1.0:
            # any button fast-forwards the pacing (real work is already done)
            if inputs.any_pressed() and not self.tasks:
                self.shown = 1.0
            return None

        self.done_loading = True
        if inputs.any_pressed():
            return "menu"
        self.hold_timer -= dt
        if self.hold_timer <= 0:
            return "menu"
        return None

    def draw(self, surf):
        if self.image:
            surf.blit(self.image, (0, 0))
        else:
            surf.fill((20, 10, 40))

        iw, ih = surf.get_size()
        # waitbar
        bar_w = int(iw * 0.6)
        bar_h = 10
        bx = (iw - bar_w) // 2
        by = ih - 26
        pygame.draw.rect(surf, BAR_BG, (bx - 2, by - 2, bar_w + 4, bar_h + 4))
        pygame.draw.rect(surf, BAR_EDGE, (bx - 2, by - 2, bar_w + 4, bar_h + 4), 1)
        fill_w = int(bar_w * self.shown)
        if fill_w > 0:
            pygame.draw.rect(surf, BAR_FILL, (bx, by, fill_w, bar_h))
            # chunky segment lines for the retro feel
            for x in range(bx, bx + fill_w, 6):
                pygame.draw.line(surf, BAR_FILL2, (x, by), (x, by + bar_h - 1))

        label = "LOADING... %d%%" % int(self.shown * 100)
        if self.done_loading:
            label = "READY!"
        text = self.game.font.render(label, False, BAR_EDGE)
        shadow = self.game.font.render(label, False, (20, 10, 20))
        tx = (iw - text.get_width()) // 2
        surf.blit(shadow, (tx + 1, by - 16 + 1))
        surf.blit(text, (tx, by - 16))
