"""Procedural 90s-style audio: rock guitar theme, jingles and SFX.

Everything is synthesized with numpy at load time so the game ships with no
binary sound files.  The style aims at early-90s PC games ("Ski or Die" era):
distorted guitar leads, chunky power chords and noisy drums.
"""

import numpy as np
import pygame

SAMPLE_RATE = 22050


# ---------------------------------------------------------------------------
# low level helpers
# ---------------------------------------------------------------------------

def _t(duration):
    return np.arange(int(SAMPLE_RATE * duration)) / SAMPLE_RATE


def _to_sound(mono, volume=1.0):
    """Convert float mono array (-1..1) to a stereo pygame Sound."""
    mono = np.clip(mono * volume, -1.0, 1.0)
    pcm = (mono * 32000).astype(np.int16)
    stereo = np.column_stack([pcm, pcm])
    return pygame.sndarray.make_sound(np.ascontiguousarray(stereo))


def _env(n, attack=0.01, release=0.05):
    """Simple attack/release envelope for n samples."""
    env = np.ones(n)
    a = max(1, int(SAMPLE_RATE * attack))
    r = max(1, int(SAMPLE_RATE * release))
    a = min(a, n)
    r = min(r, n)
    env[:a] = np.linspace(0.0, 1.0, a)
    env[n - r:] = np.linspace(1.0, 0.0, r)
    return env


def _saw(freq, t):
    return 2.0 * ((freq * t) % 1.0) - 1.0


def _square(freq, t, duty=0.5):
    return np.where((freq * t) % 1.0 < duty, 1.0, -1.0)


def _noise(n):
    return np.random.uniform(-1.0, 1.0, n)


def _lowpass(x, alpha):
    """One pole lowpass, alpha in (0,1]; smaller = darker."""
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc += alpha * (x[i] - acc)
        y[i] = acc
    return y


def _lowpass_fast(x, alpha):
    """Vectorised approximation of the one pole filter using lfilter-style
    recursion via cumulative products is slow in pure numpy; use FFT brick
    wall instead which is fine for sound effects."""
    n = len(x)
    spec = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(n, 1.0 / SAMPLE_RATE)
    cutoff = alpha * SAMPLE_RATE / 2.0
    gain = 1.0 / (1.0 + (freqs / max(cutoff, 20.0)) ** 2)
    return np.fft.irfft(spec * gain, n)


def _distort(x, drive=4.0):
    return np.tanh(x * drive)


# ---------------------------------------------------------------------------
# instruments
# ---------------------------------------------------------------------------

_NOTE_BASE = {
    "C": -9, "C#": -8, "D": -7, "D#": -6, "E": -5, "F": -4,
    "F#": -3, "G": -2, "G#": -1, "A": 0, "A#": 1, "B": 2,
}


def note_freq(name):
    """'E2' -> frequency in Hz (A4 = 440)."""
    pitch, octave = name[:-1], int(name[-1])
    semis = _NOTE_BASE[pitch] + (octave - 4) * 12
    return 440.0 * 2 ** (semis / 12.0)


def _lead_guitar(freq, duration, vibrato=5.5, vib_depth=0.012, slide_from=None):
    """Distorted saw lead with detune + vibrato: the 'guitar solo' voice."""
    t = _t(duration)
    n = len(t)
    vib = 1.0 + vib_depth * np.sin(2 * np.pi * vibrato * t) * np.minimum(t * 4, 1.0)
    f = freq * vib
    if slide_from:
        f = f * np.exp(np.linspace(np.log(slide_from / freq), 0.0, n))
    phase = np.cumsum(f) / SAMPLE_RATE
    raw = (2.0 * (phase % 1.0) - 1.0) * 0.6
    raw += (2.0 * ((phase * 1.006) % 1.0) - 1.0) * 0.4
    out = _distort(raw, 5.0)
    out = _lowpass_fast(out, 0.30)
    return out * _env(n, attack=0.004, release=min(0.08, duration * 0.4))


def _power_chord(freq, duration, chug=False):
    """Root + fifth + octave through distortion."""
    t = _t(duration)
    n = len(t)
    raw = (_saw(freq, t) + _saw(freq * 1.5, t) * 0.8 + _saw(freq * 2.0, t) * 0.5)
    out = _distort(raw * 0.5, 6.0)
    out = _lowpass_fast(out, 0.18 if chug else 0.24)
    rel = 0.03 if chug else min(0.1, duration * 0.5)
    return out * _env(n, attack=0.003, release=rel) * (0.8 if chug else 1.0)


def _bass(freq, duration):
    t = _t(duration)
    n = len(t)
    raw = _square(freq, t, duty=0.45) * 0.6 + np.sin(2 * np.pi * freq * t) * 0.4
    return _lowpass_fast(raw, 0.08) * _env(n, attack=0.004, release=0.04)


def _kick(duration=0.16):
    t = _t(duration)
    f = 120.0 * np.exp(-t * 22.0) + 42.0
    x = np.sin(2 * np.pi * np.cumsum(f) / SAMPLE_RATE)
    return x * np.exp(-t * 22.0)


def _snare(duration=0.14):
    t = _t(duration)
    n = len(t)
    x = _noise(n) * 0.8 + np.sin(2 * np.pi * 190 * t) * 0.4
    return _lowpass_fast(x, 0.5) * np.exp(-t * 26.0)


def _hihat(duration=0.05):
    t = _t(duration)
    n = len(t)
    x = _noise(n)
    x -= _lowpass_fast(x, 0.35)          # crude highpass
    return x * np.exp(-t * 60.0) * 0.6


# ---------------------------------------------------------------------------
# the theme song (rock guitar solo, Ski-or-Die-ish)
# ---------------------------------------------------------------------------

def build_theme():
    """A looping ~19s E-minor rock piece with a wailing lead solo."""
    bpm = 152.0
    beat = 60.0 / bpm
    bars = 16
    total = bars * 4 * beat
    n_total = int(SAMPLE_RATE * total) + SAMPLE_RATE
    mix = np.zeros(n_total)

    def put(sample, time_s, gain=1.0):
        i = int(time_s * SAMPLE_RATE)
        j = min(i + len(sample), n_total)
        if j > i:
            mix[i:j] += sample[: j - i] * gain

    # chord progression (classic i - VI - VII rock): Em Em C D  x4
    prog = ["E2", "E2", "C3", "D3"] * 4

    for bar in range(bars):
        t0 = bar * 4 * beat
        root = note_freq(prog[bar])
        # rhythm guitar: chug chug chug LONG pattern
        for k in range(4):
            tb = t0 + k * beat
            if k < 3:
                put(_power_chord(root, beat * 0.45, chug=True), tb, 0.30)
                put(_power_chord(root, beat * 0.40, chug=True), tb + beat * 0.5, 0.24)
            else:
                put(_power_chord(root, beat * 0.95), tb, 0.32)
        # bass follows the root, eighth notes
        for k in range(8):
            put(_bass(root / 2.0, beat * 0.45), t0 + k * beat * 0.5, 0.30)
        # drums
        for k in range(4):
            tb = t0 + k * beat
            put(_kick(), tb, 0.85)
            put(_hihat(), tb, 0.4)
            put(_hihat(), tb + beat * 0.5, 0.3)
            if k in (1, 3):
                put(_snare(), tb, 0.6)

    # --- lead solo: E minor pentatonic licks, one note pattern per 2 bars ---
    pent = ["E3", "G3", "A3", "B3", "D4", "E4", "G4", "A4", "B4", "D5", "E5"]
    rng = np.random.RandomState(7)
    licks = [
        [(0, 0.5, 5), (0.5, 0.5, 6), (1.0, 0.5, 7), (1.5, 0.5, 6),
         (2.0, 1.0, 8), (3.0, 1.0, 7), (4.0, 2.0, 5), (6.0, 2.0, 6)],
        [(0, 0.25, 5), (0.25, 0.25, 6), (0.5, 0.25, 7), (0.75, 0.25, 8),
         (1.0, 0.5, 9), (1.5, 0.5, 8), (2.0, 1.5, 10), (3.5, 0.5, 9),
         (4.0, 1.0, 8), (5.0, 1.0, 7), (6.0, 2.0, 5)],
        [(0, 1.0, 10), (1.0, 0.5, 9), (1.5, 0.5, 8), (2.0, 0.5, 7),
         (2.5, 0.5, 8), (3.0, 1.0, 9), (4.0, 0.5, 7), (4.5, 0.5, 6),
         (5.0, 1.0, 5), (6.0, 2.0, 3)],
        [(0, 0.5, 3), (0.5, 0.5, 5), (1.0, 0.5, 6), (1.5, 0.5, 7),
         (2.0, 0.5, 8), (2.5, 0.5, 9), (3.0, 1.0, 10), (4.0, 4.0, 8)],
    ]
    for half in range(8):
        t0 = half * 2 * 4 * beat
        lick = licks[half % len(licks)]
        prev_freq = None
        for (start, dur, idx) in lick:
            f = note_freq(pent[min(idx, len(pent) - 1)])
            slide = prev_freq if (dur >= 1.0 and prev_freq and rng.rand() < 0.6) else None
            put(_lead_guitar(f, dur * beat * 0.95, slide_from=slide), t0 + start * beat, 0.34)
            prev_freq = f

    mix = mix[: int(total * SAMPLE_RATE)]
    peak = np.max(np.abs(mix))
    if peak > 0:
        mix = mix / peak * 0.9
    return _to_sound(mix)


# ---------------------------------------------------------------------------
# sound effects
# ---------------------------------------------------------------------------

def build_menu_move():
    t = _t(0.07)
    x = _square(660.0, t) * 0.5
    return _to_sound(x * _env(len(t), 0.002, 0.03), 0.7)


def build_menu_select():
    t = _t(0.16)
    f = np.where(t < 0.08, 520.0, 780.0)
    phase = np.cumsum(f) / SAMPLE_RATE
    x = np.where((phase % 1.0) < 0.5, 1.0, -1.0) * 0.5
    return _to_sound(x * _env(len(t), 0.002, 0.05), 0.75)


def build_bind_ok():
    t = _t(0.22)
    x = np.sin(2 * np.pi * 880 * t) * 0.4 + np.sin(2 * np.pi * 1320 * t) * 0.25
    return _to_sound(x * _env(len(t), 0.003, 0.12), 0.7)


def build_ignition():
    dur = 1.2
    t = _t(dur)
    n = len(t)
    rumble = _lowpass_fast(_noise(n), 0.055)
    crackle = _lowpass_fast(_noise(n), 0.4) * 0.35
    ramp = np.minimum(t / 0.35, 1.0)
    x = (rumble * 1.2 + crackle) * ramp * np.concatenate(
        [np.ones(n - int(0.25 * SAMPLE_RATE)), np.linspace(1, 0.7, int(0.25 * SAMPLE_RATE))])
    boom_t = _t(0.3)
    boom = np.sin(2 * np.pi * (70 * np.exp(-boom_t * 9) + 32) * boom_t) * np.exp(-boom_t * 8)
    x[: len(boom)] += boom * 0.9
    return _to_sound(x, 0.9)


def build_engine_loop():
    dur = 2.0
    n = int(SAMPLE_RATE * dur)
    x = _lowpass_fast(_noise(n), 0.06) * 1.3 + _lowpass_fast(_noise(n), 0.25) * 0.25
    fade = int(0.05 * SAMPLE_RATE)
    x[:fade] *= np.linspace(0, 1, fade)
    x[-fade:] *= np.linspace(1, 0, fade)
    # crossfade head/tail for seamless looping
    x[:fade] += x[-fade:][::-1] * 0.5
    return _to_sound(x, 0.8)


def build_cutoff():
    t = _t(0.5)
    n = len(t)
    x = _lowpass_fast(_noise(n), 0.08) * np.exp(-t * 7.0)
    pop_t = _t(0.06)
    x[: len(pop_t)] += np.sin(2 * np.pi * 160 * pop_t) * np.exp(-pop_t * 40) * 0.8
    return _to_sound(x, 0.8)


def build_explosion():
    dur = 2.6
    t = _t(dur)
    n = len(t)
    boom_f = 90 * np.exp(-t * 3.0) + 26
    boom = np.sin(2 * np.pi * np.cumsum(boom_f) / SAMPLE_RATE) * np.exp(-t * 2.2)
    body = _lowpass_fast(_noise(n), 0.09) * np.exp(-t * 1.8)
    crack = _lowpass_fast(_noise(n), 0.5) * np.exp(-t * 9.0) * 0.8
    debris = _lowpass_fast(_noise(n), 0.3) * np.maximum(0, np.sin(2 * np.pi * 2.2 * t)) * np.exp(-t * 1.5) * 0.15
    x = boom * 1.1 + body * 1.0 + crack + debris
    return _to_sound(x / np.max(np.abs(x)) * 0.98, 1.0)


def build_touchdown():
    t = _t(0.35)
    n = len(t)
    thud = np.sin(2 * np.pi * (85 * np.exp(-t * 12) + 40) * t) * np.exp(-t * 12)
    clank = _lowpass_fast(_noise(n), 0.45) * np.exp(-t * 25) * 0.5
    return _to_sound(thud + clank, 0.85)


def build_target_reached():
    beat = 0.11
    seq = ["E5", "G5", "B5", "E5", "G5", "B5"]
    parts = []
    for i, name in enumerate(seq):
        t = _t(beat)
        x = _square(note_freq(name), t, 0.35) * 0.4
        parts.append(x * _env(len(t), 0.002, 0.04))
    return _to_sound(np.concatenate(parts), 0.7)


def _jingle(notes, beat, wave="square"):
    parts = []
    for name, dur in notes:
        t = _t(beat * dur)
        if name is None:
            parts.append(np.zeros(len(t)))
            continue
        f = note_freq(name)
        if wave == "square":
            x = _square(f, t, 0.4) * 0.35 + _square(f * 2, t, 0.4) * 0.12
        else:
            x = _saw(f, t) * 0.35
        parts.append(x * _env(len(t), 0.004, min(0.08, beat * dur * 0.4)))
    x = np.concatenate(parts)
    return _to_sound(x, 0.8)


def build_success():
    return _jingle(
        [("C4", 0.5), ("E4", 0.5), ("G4", 0.5), ("C5", 0.75), (None, 0.25),
         ("G4", 0.5), ("C5", 1.5)], 0.22)


def build_failure():
    return _jingle(
        [("E4", 0.75), ("D#4", 0.75), ("D4", 0.75), ("C#4", 1.75)], 0.3)


def build_lowfuel_warning():
    t = _t(0.4)
    x = _square(392.0, t, 0.5) * 0.3 * np.where((t % 0.2) < 0.1, 1.0, 0.0)
    return _to_sound(x, 0.7)


# ---------------------------------------------------------------------------
# the audio manager used by the game
# ---------------------------------------------------------------------------

# (name, builder) build order; used by the loading screen progress bar
BUILDERS = [
    ("menu_move", build_menu_move),
    ("menu_select", build_menu_select),
    ("bind_ok", build_bind_ok),
    ("ignition", build_ignition),
    ("engine_loop", build_engine_loop),
    ("cutoff", build_cutoff),
    ("explosion", build_explosion),
    ("touchdown", build_touchdown),
    ("target_reached", build_target_reached),
    ("success", build_success),
    ("failure", build_failure),
    ("lowfuel", build_lowfuel_warning),
    ("theme", build_theme),
]


class AudioManager:
    def __init__(self, cfg):
        self.cfg = cfg
        self.sounds = {}
        self.enabled = True
        self._engine_channel = None
        self._music_channel = None

    def add(self, name, sound):
        self.sounds[name] = sound

    def play(self, name, volume=1.0):
        if not self.enabled or name not in self.sounds:
            return
        snd = self.sounds[name]
        snd.set_volume(volume * self.cfg.audio.sfx_volume * self.cfg.audio.master_volume)
        snd.play()

    def play_music(self, name="theme", loops=-1):
        if not self.enabled or name not in self.sounds:
            return
        self.stop_music()
        snd = self.sounds[name]
        snd.set_volume(self.cfg.audio.music_volume * self.cfg.audio.master_volume)
        self._music_channel = snd.play(loops=loops)

    def stop_music(self):
        if self._music_channel is not None:
            self._music_channel.stop()
            self._music_channel = None

    def start_engine(self):
        if not self.enabled or "engine_loop" not in self.sounds:
            return
        if self._engine_channel is None or not self._engine_channel.get_busy():
            self._engine_channel = self.sounds["engine_loop"].play(loops=-1)

    def set_engine_level(self, level):
        """level 0..1 maps to loudness of the looping engine rumble."""
        if self._engine_channel is not None:
            vol = (0.25 + 0.75 * level) * self.cfg.audio.sfx_volume * self.cfg.audio.master_volume
            self._engine_channel.set_volume(vol)

    def stop_engine(self):
        if self._engine_channel is not None:
            self._engine_channel.stop()
            self._engine_channel = None
