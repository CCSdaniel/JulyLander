"""Input handling: keyboard + USB arcade buttons / joystick.

Game functions (bindable in the Settings menu):
    Select, ESC, Up, Down, Left, Right, Fire, Abort

Keyboard bindings are fixed (arrows / Enter / Esc / Space / X); joystick and
arcade-button bindings are user configurable and stored in config/controls.json.
"""

import json
import os

import pygame

from .config import CONTROLS_PATH

ACTIONS = ["Select", "ESC", "Up", "Down", "Left", "Right", "Fire", "Abort"]

KEYBOARD_MAP = {
    pygame.K_RETURN: "Select",
    pygame.K_KP_ENTER: "Select",
    pygame.K_ESCAPE: "ESC",
    pygame.K_UP: "Up",
    pygame.K_DOWN: "Down",
    pygame.K_LEFT: "Left",
    pygame.K_RIGHT: "Right",
    pygame.K_SPACE: "Fire",
    pygame.K_x: "Abort",
}

DEFAULT_JOY_BINDINGS = {
    "Select": {"type": "button", "id": 1},
    "ESC": {"type": "button", "id": 3},
    "Up": {"type": "axis", "id": 1, "dir": -1},
    "Down": {"type": "axis", "id": 1, "dir": 1},
    "Left": {"type": "axis", "id": 0, "dir": -1},
    "Right": {"type": "axis", "id": 0, "dir": 1},
    "Fire": {"type": "button", "id": 0},
    "Abort": {"type": "button", "id": 2},
}

AXIS_THRESHOLD = 0.5


def _binding_key(binding):
    """Unique hashable key for a binding descriptor."""
    if binding["type"] == "button":
        return ("button", binding["id"])
    if binding["type"] == "axis":
        return ("axis", binding["id"], binding["dir"])
    if binding["type"] == "hat":
        return ("hat", binding["id"], binding["axis"], binding["dir"])
    return None


def binding_label(binding):
    if binding is None:
        return "---"
    if binding["type"] == "button":
        return "BTN %d" % binding["id"]
    if binding["type"] == "axis":
        return "AXIS %d%s" % (binding["id"], "-" if binding["dir"] < 0 else "+")
    if binding["type"] == "hat":
        return "HAT %s%s" % (binding["axis"].upper(), "-" if binding["dir"] < 0 else "+")
    return "?"


class InputManager:
    def __init__(self):
        self.bindings = dict(DEFAULT_JOY_BINDINGS)
        self.load_bindings()
        self.joysticks = []
        self._pressed = []          # edge-triggered action presses this frame
        self._held = {a: False for a in ACTIONS}
        self._joy_held = {a: False for a in ACTIONS}
        self._key_held = {a: False for a in ACTIONS}
        self.capture_mode = False
        self.captured_binding = None
        self.init_joysticks()

    # -- setup ------------------------------------------------------------
    def init_joysticks(self):
        try:
            pygame.joystick.init()
            self.joysticks = []
            for i in range(pygame.joystick.get_count()):
                joy = pygame.joystick.Joystick(i)
                joy.init()
                self.joysticks.append(joy)
        except pygame.error:
            self.joysticks = []

    def load_bindings(self):
        if os.path.exists(CONTROLS_PATH):
            try:
                with open(CONTROLS_PATH, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                for action in ACTIONS:
                    if action in data:
                        self.bindings[action] = data[action]
            except (ValueError, OSError):
                pass

    def save_bindings(self):
        try:
            with open(CONTROLS_PATH, "w", encoding="utf-8") as fh:
                json.dump(self.bindings, fh, indent=4)
        except OSError:
            pass

    def set_binding(self, action, binding):
        # remove the binding from any other action that used it
        key = _binding_key(binding)
        for other, b in list(self.bindings.items()):
            if other != action and b is not None and _binding_key(b) == key:
                self.bindings[other] = None
        self.bindings[action] = binding
        self.save_bindings()

    # -- per-frame processing ---------------------------------------------
    def begin_frame(self):
        self._pressed = []

    def process_event(self, event):
        """Feed every pygame event here.  Returns nothing; query pressed()/held()."""
        if event.type in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
            self.init_joysticks()
            return

        if self.capture_mode:
            binding = self._event_to_binding(event)
            if binding is not None:
                self.captured_binding = binding
                return
            # keyboard still handled below so Esc can cancel capture

        if event.type == pygame.KEYDOWN:
            action = KEYBOARD_MAP.get(event.key)
            if action:
                self._pressed.append(action)
                self._key_held[action] = True
        elif event.type == pygame.KEYUP:
            action = KEYBOARD_MAP.get(event.key)
            if action:
                self._key_held[action] = False
        elif event.type == pygame.JOYBUTTONDOWN:
            self._joy_edge("button", event.button, None, down=True)
        elif event.type == pygame.JOYBUTTONUP:
            self._joy_edge("button", event.button, None, down=False)
        elif event.type == pygame.JOYAXISMOTION:
            self._joy_axis(event.axis, event.value)
        elif event.type == pygame.JOYHATMOTION:
            self._joy_hat(event.hat, event.value)

    def _joy_edge(self, kind, ident, direction, down):
        for action, binding in self.bindings.items():
            if binding is None or binding["type"] != kind:
                continue
            if binding["id"] != ident:
                continue
            if down and not self._joy_held[action]:
                self._pressed.append(action)
            self._joy_held[action] = down

    def _joy_axis(self, axis, value):
        for action, binding in self.bindings.items():
            if binding is None or binding["type"] != "axis" or binding["id"] != axis:
                continue
            active = (value * binding["dir"]) > AXIS_THRESHOLD
            if active and not self._joy_held[action]:
                self._pressed.append(action)
            self._joy_held[action] = active

    def _joy_hat(self, hat, value):
        hx, hy = value
        for action, binding in self.bindings.items():
            if binding is None or binding["type"] != "hat" or binding["id"] != hat:
                continue
            val = hx if binding["axis"] == "x" else hy
            active = (val * binding["dir"]) > 0
            if active and not self._joy_held[action]:
                self._pressed.append(action)
            self._joy_held[action] = active

    @staticmethod
    def _event_to_binding(event):
        if event.type == pygame.JOYBUTTONDOWN:
            return {"type": "button", "id": event.button}
        if event.type == pygame.JOYAXISMOTION and abs(event.value) > 0.6:
            return {"type": "axis", "id": event.axis,
                    "dir": 1 if event.value > 0 else -1}
        if event.type == pygame.JOYHATMOTION and event.value != (0, 0):
            hx, hy = event.value
            if abs(hx) >= abs(hy) and hx != 0:
                return {"type": "hat", "id": event.hat, "axis": "x",
                        "dir": 1 if hx > 0 else -1}
            if hy != 0:
                return {"type": "hat", "id": event.hat, "axis": "y",
                        "dir": 1 if hy > 0 else -1}
        return None

    # -- queries ------------------------------------------------------------
    def pressed(self, action):
        return action in self._pressed

    def any_pressed(self):
        return list(self._pressed)

    def held(self, action):
        return self._key_held[action] or self._joy_held[action]

    # -- binding capture (settings menu) -------------------------------------
    def start_capture(self):
        self.capture_mode = True
        self.captured_binding = None

    def end_capture(self):
        self.capture_mode = False
        binding = self.captured_binding
        self.captured_binding = None
        return binding
