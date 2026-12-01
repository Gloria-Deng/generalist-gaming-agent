"""Fast brief-driven safety policy for unseen browser games.

It is deliberately model-free: start menus immediately, keep inputs flowing while a
planner thinks, and use the advertised controls to choose a sensible action family.
"""
from gga.protocol import Action


class Agent:
    def __init__(self):
        self.last_elapsed = 1e9
        self.steps = 0
        self.mode = "explore"

    def _reset(self, obs):
        if obs.elapsed_s < self.last_elapsed - 1.0:
            self.steps = 0
            brief = " ".join(str(obs.info.get(k, "")) for k in ("title", "genre", "description", "controls")).lower()
            if any(word in brief for word in ("fire", "shoot", "shooter", "blast", "enemy ships")):
                self.mode = "shooter"
            elif any(word in brief for word in ("steer", "driving", "drive a", "racing", "road")):
                self.mode = "racer"
            elif any(word in brief for word in ("jump", "platform", "runner", "duck")):
                self.mode = "platformer"
            elif "mouse" in brief and not any(word in brief for word in ("arrow", "wasd", "space", "key")):
                self.mode = "mouse"
            elif any(word in brief for word in ("click", "tap", "puzzle", "place", "build")):
                self.mode = "clicker"
            else:
                self.mode = "explore"
        self.last_elapsed = obs.elapsed_s

    @staticmethod
    def _sequence(steps):
        return Action("sequence", {"steps": steps}, {"policy": "brief_autopilot"})

    def step(self, obs, tools):
        self._reset(obs)
        self.steps += 1
        w, h = int(obs.info.get("width", 1600)), int(obs.info.get("height", 1000))
        cx, cy = w // 2, h // 2
        if self.steps <= 3:
            if self.steps == 1:
                return Action("press_key", {"key": "Space", "hold_ms": 100})
            if self.steps == 2:
                return Action("press_key", {"key": "Enter", "hold_ms": 100})
            return Action("click", {"x": cx, "y": cy})

        phase = (self.steps - 4) % 16
        directions = ("ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp")
        key = directions[(phase // 2) % 4]
        if self.mode == "shooter":
            x = cx + (-90 if phase % 4 < 2 else 90)
            y = cy + (45 if phase < 8 else -45)
            return self._sequence([{"keys": [key], "buttons": ["left"], "x": x, "y": y, "duration_ms": 650}])
        if self.mode == "racer":
            key = "ArrowLeft" if phase < 8 else "ArrowRight"
            return self._sequence([{"keys": [key], "buttons": ["left"], "x": cx, "y": cy, "duration_ms": 650}])
        if self.mode == "platformer":
            if phase % 4 == 0:
                return Action("press_key", {"key": "Space", "hold_ms": 120})
            return Action("hold_keys", {"keys": [key], "duration_ms": 650})
        if self.mode == "mouse":
            positions = ((.22, .55), (.78, .55), (.50, .25), (.50, .78))
            x, y = positions[(phase // 2) % 4]
            return self._sequence([{"keys": [], "buttons": ["left"], "x": int(w*x), "y": int(h*y), "duration_ms": 500}])
        if self.mode == "clicker":
            positions = ((.25, .25), (.75, .25), (.25, .75), (.75, .75), (.50, .50), (.35, .60), (.65, .40))
            x, y = positions[(phase // 2) % len(positions)]
            return Action("click", {"x": int(w*x), "y": int(h*y)})
        if phase == 14:
            return Action("press_key", {"key": "r", "hold_ms": 80})
        if phase == 15:
            return Action("press_key", {"key": "Enter", "hold_ms": 80})
        return Action("hold_keys", {"keys": [key], "duration_ms": 650})
