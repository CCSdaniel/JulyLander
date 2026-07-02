"""Main menu: background image with selectable options on top."""

import pygame

TITLE_COLOR = (255, 220, 120)
TITLE_SHADOW = (120, 40, 20)
ITEM_COLOR = (220, 218, 240)
ITEM_DIM = (140, 130, 160)
SELECT_COLOR = (255, 240, 140)

OPTIONS = ["START GAME", "SETTINGS", "QUIT"]


class MenuScene:
    def __init__(self, game):
        self.game = game
        self.index = 0
        self.time = 0.0
        self.background = self._make_background()

    def _make_background(self):
        iw, ih = self.game.internal.get_size()
        bg = pygame.Surface((iw, ih))
        src = getattr(self.game, "menu_background", None)
        if src is not None:
            bg.blit(pygame.transform.scale(src, (iw, ih)), (0, 0))
        else:
            bg.fill((30, 14, 50))
        # darken so the text pops
        dark = pygame.Surface((iw, ih), pygame.SRCALPHA)
        dark.fill((10, 5, 25, 140))
        bg.blit(dark, (0, 0))
        return bg

    def update(self, dt, inputs):
        self.time += dt
        if inputs.pressed("Up"):
            self.index = (self.index - 1) % len(OPTIONS)
            self.game.audio.play("menu_move")
        if inputs.pressed("Down"):
            self.index = (self.index + 1) % len(OPTIONS)
            self.game.audio.play("menu_move")
        if inputs.pressed("Select"):
            self.game.audio.play("menu_select")
            if self.index == 0:
                return "game"
            if self.index == 1:
                return "settings"
            return "quit"
        return None

    def draw(self, surf):
        surf.blit(self.background, (0, 0))
        iw, ih = surf.get_size()

        title = "ROCKET HOPPER"
        big = self.game.font_big
        t_sh = big.render(title, False, TITLE_SHADOW)
        t = big.render(title, False, TITLE_COLOR)
        tx = (iw - t.get_width()) // 2
        surf.blit(t_sh, (tx + 2, 34 + 2))
        surf.blit(t, (tx, 34))
        sub = self.game.font_small.render("A DESERT HOP-DEMONSTRATOR ADVENTURE", False, ITEM_DIM)
        surf.blit(sub, ((iw - sub.get_width()) // 2, 34 + t.get_height() + 2))

        base_y = ih // 2 + 10
        for i, option in enumerate(OPTIONS):
            selected = (i == self.index)
            color = SELECT_COLOR if selected else ITEM_COLOR
            text = self.game.font.render(option, False, color)
            x = (iw - text.get_width()) // 2
            y = base_y + i * 22
            if selected:
                blink = int(self.time * 4) % 2 == 0
                if blink:
                    arrow = self.game.font.render(">", False, SELECT_COLOR)
                    surf.blit(arrow, (x - 14, y))
                    arrow2 = self.game.font.render("<", False, SELECT_COLOR)
                    surf.blit(arrow2, (x + text.get_width() + 6, y))
            shadow = self.game.font.render(option, False, (15, 8, 22))
            surf.blit(shadow, (x + 1, y + 1))
            surf.blit(text, (x, y))

        hint = self.game.font_small.render(
            "UP/DOWN: MOVE   SELECT/ENTER: CHOOSE", False, ITEM_DIM)
        surf.blit(hint, ((iw - hint.get_width()) // 2, ih - 14))
