"""Source-informed Stay off the Line specialist for remote OpenJam evaluation.

The game environment uses a 50x8 DOM grid. The player is green, enemies are brown,
and shots are yellow. Score grows with the player's x coordinate, so the policy
keeps to the safe right side and rejects moves into current or next-tick danger.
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
        self.last_attack_at = -999.0
        self.origin = None
        self.cell = None

    @staticmethod
    def _frame(obs):
        return np.asarray(Image.open(io.BytesIO(obs.image)).convert("RGB"))

    def _reset(self, elapsed):
        if elapsed < self.last_elapsed - 1.0:
            self.last_player_at = -999.0
            self.last_start_at = -999.0
            self.last_attack_at = -999.0
            self.origin = None
            self.cell = None
        self.last_elapsed = elapsed

    def step(self, obs, tools):
        elapsed = float(getattr(obs, "elapsed_s", 0.0) or 0.0)
        self._reset(elapsed)
        frame = self._frame(obs)
        r = frame[:, :, 0].astype(np.int16)
        g = frame[:, :, 1].astype(np.int16)
        b = frame[:, :, 2].astype(np.int16)
        h, w = r.shape

        green = (r < 75) & (g > 85) & (g < 180) & (b < 80)
        ys, xs = np.nonzero(green)
        if len(xs) < 20:
            # A high-score prompt can appear after death. Enter accepts it; Space
            # then restarts from the game-over screen.
            if elapsed - self.last_start_at > 0.35:
                self.last_start_at = elapsed
                key = "Enter" if elapsed - self.last_player_at < 2.0 else "Space"
                return Action("press_key", {"key": key, "hold_ms": 80}, {"phase": "recover"})
            return Action("skip", {}, {"phase": "recover_wait"})

        x0, x1 = int(xs.min()), int(xs.max()) + 1
        y0, y1 = int(ys.min()), int(ys.max()) + 1
        cw, ch = x1 - x0, y1 - y0
        if cw < 4 or ch < 5 or cw > w * 0.1 or ch > h * 0.1:
            return Action("skip", {}, {"phase": "acquire"})
        px, py = (x0 + x1 - 1) / 2.0, (y0 + y1 - 1) / 2.0
        if self.origin is None:
            # The game starts the player at cell (0, 4).
            self.origin = (px, py - 4 * ch)
            self.cell = (cw, ch)
        cw, ch = self.cell
        gx = int(round((px - self.origin[0]) / cw))
        gy = int(round((py - self.origin[1]) / ch))
        gx, gy = max(0, min(49, gx)), max(0, min(7, gy))
        self.last_player_at = elapsed

        brown = ((r > 85) & (r < 210) & (g > 35) & (g < 180) & (b < 125)
                 & (r > g + 25))
        yellow = (r > 215) & (g > 205) & (b < 145)
        danger = set()
        heads = []
        shots = []
        for mask in (brown, yellow):
            hy, hx = np.nonzero(mask)
            for sy, sx in zip(hy[::3], hx[::3]):
                ex = int(round((float(sx) - self.origin[0]) / cw))
                ey = int(round((float(sy) - self.origin[1]) / ch))
                if 0 <= ex < 50 and 0 <= ey < 8:
                    danger.add((ex, ey))
                    if mask is brown:
                        heads.append((ex, ey))
                    else:
                        shots.append((ex, ey))
        # Enemy heads choose left-up, right, or left-down on the next 250 ms tick.
        for ex, ey in heads:
            for nx, ny in ((ex - 1, ey - 1), (ex + 1, ey), (ex - 1, ey + 1)):
                if 0 <= nx < 50 and 0 <= ny < 8:
                    danger.add((nx, ny))
        # Shots advance right and can be friendly fire.
        for ex, ey in shots:
            for nx in (ex + 1, ex + 2):
                if 0 <= nx < 50:
                    danger.add((nx, ey))

        # Use a charged weak cut only from a currently safe cell; it travels right,
        # away from the player, and clears enemies in its row.
        fuchsia = (r > 180) & (b > 170) & (g < 90)
        fy, fx = np.nonzero(fuchsia)
        charged = len(fx) > 30 and (int(fx.max()) - int(fx.min()) + 1) > w * 0.12
        if (charged and elapsed - self.last_attack_at > 1.0 and gx < 49
                and (gx, gy) not in danger and (gx + 1, gy) not in danger):
            self.last_attack_at = elapsed
            return Action("press_key", {"key": "k", "hold_ms": 60}, {"phase": "cut"})

        candidates = [(gx, gy, "")]
        for dx, dy, key in ((1, 0, "d"), (-1, 0, "a"), (0, -1, "w"), (0, 1, "s")):
            nx, ny = gx + dx, gy + dy
            if 0 <= nx < 50 and 0 <= ny < 8:
                candidates.append((nx, ny, key))
        safe = [c for c in candidates if c[:2] not in danger]
        if not safe:
            return Action("skip", {}, {"phase": "trapped"})
        # Column 47 retains two cells of reaction distance from the spawn edge.
        target_x = 47
        choice = max(safe, key=lambda c: (c[0] == target_x, c[0], -abs(c[1] - gy)))
        key = choice[2]
        if not key:
            return Action("skip", {}, {"phase": "hold"})
        return Action("press_key", {"key": key, "hold_ms": 50}, {"phase": "move"})
