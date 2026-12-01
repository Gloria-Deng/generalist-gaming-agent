"""Chunked open-loop policy for the published Off Line sample game."""
import io
import math

import numpy as np
from PIL import Image

from gga.protocol import Action
from offline_trajectory import ACTIONS

CHUNK_BLOCKS = 250       # 50 game seconds
MAX_RUN_BLOCKS = 50      # duration_frames <= 200


class Agent:
    def __init__(self):
        self.last_elapsed = float("inf")
        self.started = False
        self.origin = None
        self.pending_origin = None
        self.last_start = -999.0
        self.lost_since = None
        self.opening = None
        self.waiting = False
        self.chunk_end = None

    def _reset_attempt(self, obs):
        self.started = False
        self.origin = None
        self.pending_origin = None
        self.lost_since = obs.elapsed_s
        self.opening = None
        self.waiting = False
        self.chunk_end = None

    def _playing(self, image):
        arr = np.asarray(Image.open(io.BytesIO(image)).convert("RGB"))
        y0, x0 = (arr.shape[0] - 512) // 2, (arr.shape[1] - 512) // 2
        arr = arr[y0:y0 + 512, x0:x0 + 512]
        r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
        mask = ((r < 35) & (g < 35) & (b < 35)) | ((r < 120) & (g > 80) & (g < 200) & (b > 170))
        return int(mask[350:512].sum()) > 600

    def _scene(self, jpeg):
        im = Image.open(io.BytesIO(jpeg)).convert("L").resize((80, 45))
        return np.asarray(im, dtype=np.float32) / 255.0

    def _chunk(self, start):
        start = max(0, min(len(ACTIONS) - 1, int(start)))
        end = min(len(ACTIONS), start + CHUNK_BLOCKS)
        steps = []
        i = start
        while i < end:
            move = ACTIONS[i]
            j = i + 1
            while j < end and ACTIONS[j] == move:
                j += 1
            keys = [] if move == 0 else ["ArrowRight" if move > 0 else "ArrowLeft"]
            run = i
            while run < j:
                part = min(MAX_RUN_BLOCKS, j - run)
                steps.append({"keys": keys, "duration_frames": 4 * part})
                run += part
            i = j
        steps.append({"keys": [], "duration_frames": 0})
        return Action("sequence", {"steps": steps}, {"chunk_start": start, "chunk_end": end}), end

    def step(self, obs, tools):
        if obs.elapsed_s < self.last_elapsed - 1.0:
            self._reset_attempt(obs)
        self.last_elapsed = obs.elapsed_s
        playing = self._playing(obs.image)
        scene = self._scene(obs.image)
        if self.opening is None:
            self.opening = scene
        distance = float(np.mean(np.abs(scene - self.opening)))
        if playing or (self.started and distance > 0.02) or (not self.started and self.pending_origin is not None and distance > 0.10):
            self.lost_since = None
            if not self.started:
                self.started = True
                self.origin = self.pending_origin if self.pending_origin is not None else obs.elapsed_s - 0.2
                self.waiting = False
                self.chunk_end = None
        else:
            if self.lost_since is None:
                self.lost_since = obs.elapsed_s
            if not self.started:
                if obs.elapsed_s - self.last_start > 0.8:
                    self.last_start = obs.elapsed_s
                    self.pending_origin = obs.elapsed_s
                    return Action("press_key", {"key": "Space", "hold_ms": 100}, {"phase": "start"})
                return Action("skip", {}, {"phase": "menu_wait"})
            if obs.elapsed_s - self.lost_since > 3.0:
                self._reset_attempt(obs)
                if obs.elapsed_s - self.last_start > 0.8:
                    self.last_start = obs.elapsed_s
                    self.pending_origin = obs.elapsed_s
                    return Action("press_key", {"key": "Space", "hold_ms": 100}, {"phase": "restart"})
            return Action("skip", {}, {"phase": "lost"})

        if self.waiting:
            remaining = float(getattr(obs, "program_left_s", 0.0) or 0.0)
            if remaining > 0.65:
                return Action("skip", {}, {"phase": "program", "remaining": round(remaining, 2)})
            if remaining <= 0.05:
                start = self.chunk_end
            else:
                blocks_left = max(0, int(math.ceil(remaining / 0.2 - 1e-6)))
                start = self.chunk_end - blocks_left + 1
            self.waiting = False
        else:
            start = int(round((obs.elapsed_s - self.origin + 0.2) / 0.2))
        if start >= len(ACTIONS):
            return Action("sequence", {"steps": [{"keys": [], "duration_frames": 0}]}, {"phase": "done"})
        action, self.chunk_end = self._chunk(start)
        self.waiting = True
        return action
