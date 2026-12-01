"""Source-informed BitTrip specialist for remote OpenJam evaluation.

The game draws a scrolling green corridor on an 800x400 canvas and a
10x10 dark-green player. Only keydown events matter, so each observation picks
the direction whose next 0.2 s movement is closest to the corridor centre.
"""
import io

import numpy as np
from PIL import Image

from gga.protocol import Action


class Agent:
    def __init__(self):
        self.last_elapsed = float("inf")
        self.last_player_at = -999.0
        self.last_start_at = -999.0
        self.steps = 0

    @staticmethod
    def _view(obs):
        image = Image.open(io.BytesIO(obs.image)).convert("RGB")
        return np.asarray(image)

    def step(self, obs, tools):
        elapsed = float(getattr(obs, "elapsed_s", 0.0) or 0.0)
        if elapsed < self.last_elapsed - 1.0:
            self.steps = 0
            self.last_player_at = -999.0
            self.last_start_at = -999.0
        self.last_elapsed = elapsed
        self.steps += 1

        frame = self._view(obs)
        r = frame[:, :, 0].astype(np.int16)
        g = frame[:, :, 1].astype(np.int16)
        b = frame[:, :, 2].astype(np.int16)
        green = (g > 120) & (g < 245) & (r > 45) & (r < 195) & (b < 175) & (g - r > 25)
        ys, xs = np.nonzero(green)
        if len(xs) < 100:
            if elapsed - self.last_start_at > 0.5:
                self.last_start_at = elapsed
                return Action("press_key", {"key": "Space", "hold_ms": 80}, {"phase": "start"})
            return Action("skip", {}, {"phase": "menu_wait"})

        # The corridor dominates the canvas. Text is inside the same bounding box.
        x0, x1 = int(xs.min()), int(xs.max()) + 1
        y0, y1 = int(ys.min()), int(ys.max()) + 1
        width, height = x1 - x0, y1 - y0
        if width < 200 or height < 80:
            if elapsed - self.last_start_at > 0.5:
                self.last_start_at = elapsed
                return Action("press_key", {"key": "Space", "hold_ms": 80}, {"phase": "start"})
            return Action("skip", {}, {"phase": "menu_wait"})

        # Player x = ceil(canvas_width / 50), inside tile 1 (x=16..31).
        sx0 = x0 + max(1, int(width * 0.022))
        sx1 = min(x1, x0 + max(sx0 - x0 + 2, int(width * 0.038)))
        columns = green[:, sx0:sx1]
        occupied = columns.any(axis=1)
        cy = None
        if occupied.any():
            top, bottom = np.nonzero(occupied)[0][[0, -1]]
            if bottom - top >= 20:
                cy = (float(top) + float(bottom)) / 2.0

        # The canvas background is #1f8a13 (31,138,19); the player is #19700f
        # (25,112,15). A broad dark-green mask confuses the entire canvas with
        # the player, so keep the green channel below the background value.
        dark = (r < 40) & (g > 85) & (g < 130) & (b < 35) & (g > r * 2.0)
        player_y = np.nonzero(dark[:, sx0:sx1].any(axis=1))[0]
        if len(player_y) == 0 or cy is None:
            if elapsed - self.last_player_at > 1.0 and elapsed - self.last_start_at > 0.5:
                self.last_start_at = elapsed
                return Action("press_key", {"key": "Space", "hold_ms": 80}, {"phase": "restart"})
            return Action("skip", {}, {"phase": "acquire"})

        py = float(np.median(player_y))
        self.last_player_at = elapsed
        # The game moves 2 px per rendered frame (~120 px/s). At a 5 Hz decision
        # rate, reversing around the centre keeps the excursion near +/-24 px.
        key = "ArrowUp" if py > cy + 1.0 else "ArrowDown"
        return Action("press_key", {"key": key, "hold_ms": 40}, {"phase": "track"})
