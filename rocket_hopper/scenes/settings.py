"""Settings: assign physical arcade buttons / joystick to game functions.

Select a function, then press the desired button (or move the joystick /
hat) to bind it.  Bindings are saved to config/controls.json.
"""

import pygame

from ..inputs import ACTIONS, binding_label

BG = (18, 12, 34)
HEADER = (255, 220, 120)
ROW = (200, 198, 224)
ROW_DIM = (130, 126, 156)
SELECT = (255, 240, 140)
BIND = (120, 240, 140)
CAPTURE = (255, 120, 80)


class SettingsScene:
    def __init__(self, game):
        self.game = game
        self.index = 0
        self.capturing = False
        self.time = 0.0
        self.rows = list(ACTIONS) + ["BACK"]

    def update(self, dt, inputs):
        self.time += dt

        if self.capturing:
            binding = inputs.end_capture() if inputs.captured_binding else None
            if binding is not None:
                inputs.set_binding(self.rows[self.index], binding)
                self.capturing = False
                self.game.audio.play("bind_ok")
                return None
            inputs.start_capture()      # keep capture mode armed
            if inputs.pressed("ESC"):   # keyboard Esc cancels
                inputs.end_capture()
                self.capturing = False
                self.game.audio.play("menu_move")
            return None

        if inputs.pressed("Up"):
            self.index = (self.index - 1) % len(self.rows)
            self.game.audio.play("menu_move")
        if inputs.pressed("Down"):
            self.index = (self.index + 1) % len(self.rows)
            self.game.audio.play("menu_move")
        if inputs.pressed("ESC"):
            return "menu"
        if inputs.pressed("Select"):
            self.game.audio.play("menu_select")
            if self.rows[self.index] == "BACK":
                return "menu"
            self.capturing = True
            inputs.start_capture()
        return None

    def draw(self, surf):
        surf.fill(BG)
        iw, ih = surf.get_size()

        title = self.game.font_big.render("SETTINGS", False, HEADER)
        surf.blit(title, ((iw - title.get_width()) // 2, 14))
        sub = self.game.font_small.render(
            "ASSIGN ARCADE BUTTONS / JOYSTICK TO FUNCTIONS", False, ROW_DIM)
        surf.blit(sub, ((iw - sub.get_width()) // 2, 14 + title.get_height() + 2))

        n_joy = len(self.game.inputs.joysticks)
        joy = self.game.font_small.render(
            "%d USB CONTROLLER%s DETECTED" % (n_joy, "" if n_joy == 1 else "S"),
            False, BIND if n_joy else CAPTURE)
        surf.blit(joy, ((iw - joy.get_width()) // 2, 14 + title.get_height() + 14))

        top = 78
        row_h = 17
        col_fn = iw // 2 - 120
        col_bind = iw // 2 + 60
        for i, row in enumerate(self.rows):
            y = top + i * row_h
            selected = (i == self.index)
            color = SELECT if selected else (ROW if row != "BACK" else ROW_DIM)
            if selected and int(self.time * 4) % 2 == 0:
                arrow = self.game.font.render(">", False, SELECT)
                surf.blit(arrow, (col_fn - 16, y))
            label = self.game.font.render(row, False, color)
            surf.blit(label, (col_fn, y))
            if row != "BACK":
                if selected and self.capturing:
                    txt = "PRESS A BUTTON..." if int(self.time * 3) % 2 == 0 else ""
                    bind = self.game.font.render(txt, False, CAPTURE)
                else:
                    bind = self.game.font.render(
                        binding_label(self.game.inputs.bindings.get(row)), False, BIND)
                surf.blit(bind, (col_bind, y))

        hint = self.game.font_small.render(
            "SELECT: REBIND   ESC: BACK   (KEYBOARD KEYS STAY FIXED)", False, ROW_DIM)
        surf.blit(hint, ((iw - hint.get_width()) // 2, ih - 14))
