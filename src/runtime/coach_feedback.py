"""Keep advisory actions tied to the observation that produced them."""

import re
from collections import deque

import numpy as np
from PIL import Image


class CoachFeedback:
    def __init__(self):
        self.current = None
        self.request = None
        self.request_time = 0.0
        self.action_origin = None
        self.running = None
        self.outcomes = deque(maxlen=32)
        self.motion = 0.0

    def observe(self, obs, frame, action_label):
        current = np.asarray(frame.resize((32, 20), Image.Resampling.BOX), dtype=np.float32) / 255
        if self.current is not None:
            self.motion = float(np.abs(current - self.current).mean())
            if self.running is not None:
                self.outcomes.append((self.running, self.motion))
        self.current = current

        # The new action starts at this observation. The rendered change above
        # belongs to the input that ran between this observation and the last.
        report = obs.last_action or {}
        if report.get('dropped') or not obs.program:
            self.running = None
        if report.get('ok') and report.get('tool') != 'skip' and not report.get('notice'):
            self.running = action_label if obs.program else None

    def request_plan(self, elapsed):
        self.request = self.current
        self.request_time = elapsed
        readings = {}
        for action, change in self.outcomes:
            readings.setdefault(action, []).append(change)
        rows = []
        for action, changes in list(readings.items())[-5:]:
            if len(changes) >= 2:
                mean = sum(changes) / len(changes)
                rows.append(f'{action[:90]}: {len(changes)} intervals, mean visual change {mean:.1%}')
        return '\n'.join(rows)

    def current_advice(self, reply, elapsed, parse_program):
        if self.request is None or self.current is None:
            return reply

        difference = np.abs(self.current - self.request)
        changed = difference.mean(axis=2)
        same_scene = float(changed.mean()) < 0.16 and float((changed > 0.20).mean()) < 0.38
        if not same_scene:
            # Keep learned controls and rules across a scene change. Screen
            # descriptions, queued actions and new controllers expire together.
            knowledge = re.findall(r'(?im)^\s*(?:RULES|LEARNED)\s*:[^\n]*', reply.split('```', 1)[0])
            return '\n'.join(knowledge)

        action = re.search(r'(?im)^\s*ACT\s*:\s*([^\n]+)', reply)
        if action is None:
            return reply
        if not self._valid_action(action.group(1), elapsed - self.request_time, changed, parse_program):
            return reply[:action.start()] + reply[action.end():]
        self.action_origin = (self.request, self.request_time)
        return reply

    def action_is_current(self, command, elapsed, parse_program):
        if self.action_origin is None or self.current is None:
            return False
        frame, observed_at = self.action_origin
        changed = np.abs(self.current - frame).mean(axis=2)
        return float(changed.mean()) < 0.16 and self._valid_action(
            command, elapsed - observed_at, changed, parse_program
        )

    @staticmethod
    def _valid_action(command, age, changed, parse_program):
        if age > 10:
            return False
        for op in parse_program(command):
            for name in ('xy', 'xy2'):
                point = op.get(name)
                if point is None:
                    continue
                x, y = round(point[0] * 31 / 999), round(point[1] * 19 / 999)
                patch = changed[max(y - 1, 0):y + 2, max(x - 1, 0):x + 2]
                if age > 5 or float(patch.mean()) > 0.12:
                    return False
        return True
