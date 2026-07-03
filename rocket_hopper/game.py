"""Application shell: window, low-res internal surface, scene management."""

import os
import sys

import pygame

from .audio import SAMPLE_RATE, AudioManager
from .config import ASSETS_DIR, load_config
from .inputs import InputManager
from .scenes import GameplayScene, LoadingScene, MenuScene, SettingsScene


class Game:
    def __init__(self):
        self.cfg = load_config()
        d = self.cfg.display

        pygame.mixer.pre_init(SAMPLE_RATE, -16, 2, 512)
        pygame.init()
        try:
            pygame.mixer.init(SAMPLE_RATE, -16, 2, 512)
        except pygame.error:
            print("WARNING: audio device unavailable, running silent")

        flags = pygame.FULLSCREEN | pygame.SCALED if d.fullscreen else 0
        self.window = pygame.display.set_mode((d.window_width, d.window_height), flags)
        pygame.display.set_caption("Rocket Hopper")
        pygame.mouse.set_visible(False)

        # everything renders on a low-res surface, then scales up: chunky pixels
        self.internal = pygame.Surface((d.internal_width, d.internal_height))

        self.font_big = pygame.font.Font(None, 26)
        self.font = pygame.font.Font(None, 16)
        self.font_small = pygame.font.Font(None, 12)

        self.audio = AudioManager(self.cfg)
        if not pygame.mixer.get_init():
            self.audio.enabled = False
        self.inputs = InputManager()

        self.menu_background = None
        self.clock = pygame.time.Clock()
        self.scene = LoadingScene(self)
        self.running = True

    # ------------------------------------------------------------------
    def prerender_world_layers(self):
        """Called from the loading screen; also prepares the menu backdrop."""
        path = os.path.join(ASSETS_DIR, "loading_screen.png")
        try:
            self.menu_background = pygame.image.load(path).convert()
        except (pygame.error, FileNotFoundError):
            self.menu_background = None

    def switch_scene(self, name):
        if name == "quit":
            self.running = False
            return
        self.audio.stop_engine()
        if name == "menu":
            self.scene = MenuScene(self)
            # keep the theme rolling in menus; restart it if it stopped
            channel = self.audio._music_channel
            if channel is None or not channel.get_busy():
                self.audio.play_music("theme")
        elif name == "settings":
            self.scene = SettingsScene(self)
        elif name == "game":
            self.audio.stop_music()
            self.scene = GameplayScene(self)

    # ------------------------------------------------------------------
    def run(self):
        d = self.cfg.display
        while self.running:
            dt = min(0.05, self.clock.tick(d.fps) / 1000.0)

            self.inputs.begin_frame()
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                self.inputs.process_event(event)

            nxt = self.scene.update(dt, self.inputs)
            if nxt:
                self.switch_scene(nxt)
                if not self.running:
                    break

            self.scene.draw(self.internal)
            pygame.transform.scale(self.internal, self.window.get_size(), self.window)
            pygame.display.flip()

        pygame.quit()


def main():
    Game().run()
    sys.exit(0)
