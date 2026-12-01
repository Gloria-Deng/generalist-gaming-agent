"""Remote synthetic safety test for v43's validated-specialist router."""
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

try:
    from gga.protocol import Action
except ImportError:
    # National fallback has no full GGA harness; the router test only needs
    # the Action value object's tool/params interface.
    import sys
    import types

    class Action:
        def __init__(self, tool, params=None, metadata=None):
            self.tool = tool
            self.params = params or {}
            self.metadata = metadata or {}

    gga_stub = types.ModuleType("gga")
    protocol_stub = types.ModuleType("gga.protocol")
    protocol_stub.Action = Action
    gga_stub.protocol = protocol_stub
    sys.modules["gga"] = gga_stub
    sys.modules["gga.protocol"] = protocol_stub

notebook_path = Path(sys.argv[1])
notebook = json.loads(notebook_path.read_text(encoding="utf-8"))
code = ["".join(c.get("source", [])) for c in notebook["cells"] if c.get("cell_type") == "code"]
router_cells = [s for s in code if "class SpecialistAgent" in s and "SPECIALIST_PATTERNS" in s]
assert len(router_cells) == 1
assert sum("MODEL_AGENT = SpecialistAgent" in s for s in code) == 1
assert any("class Agent(Dispatch)" in s and "StartStepAgent()" in s for s in code)


class StubController:
    def __init__(self):
        self.last_action = "stub-none"
        self.thought_s = 0.0
        self.steps = 0
        self.resets = 0
        self.passive = 0
        self.external = []
        self.pointer = None

    def reset_game(self):
        self.resets += 1
        self.last_action = "stub-reset"

    def observe_passive(self, obs, info=None):
        self.passive += 1

    def record_external_action(self, el, cmd):
        self.external.append((el, cmd))

    def sync_pointer(self, px, py):
        self.pointer = (px, py)

    def step(self, obs, tools):
        self.steps += 1
        self.last_action = "stub-step"
        return Action("skip")


class Obs:
    def __init__(self, game_id, elapsed=1.0):
        self.info = {"game_id": game_id, "title": "", "description": "", "controls": ""}
        self.elapsed_s = elapsed


class FakeSpecialist:
    def __init__(self):
        self.steps = 0

    def step(self, obs, tools):
        self.steps += 1
        return Action("press_key", {"key": "Space", "hold_ms": 50})


namespace = {"__name__": "gga_v43_router_test", "time": time, "np": np,
             "Image": Image, "Action": Action, "ControllerAgent": StubController}
exec(compile(router_cells[0], str(notebook_path), "exec"), namespace)
approved = [row[0] for row in namespace["SPECIALIST_PATTERNS"]]
assert approved and len(approved) == len(set(approved))
for game, class_name, patterns in namespace["SPECIALIST_PATTERNS"]:
    assert class_name in namespace and patterns
    namespace[class_name] = FakeSpecialist

agent = namespace["SpecialistAgent"]()
unknown = Obs("unseen_game")
assert agent.step(unknown, []).tool == "skip"
assert agent.specialist is None and agent.base.steps == 1
initial_resets = agent.base.resets
for elapsed in (1.2, 1.4, 1.6):
    assert agent.step(Obs("unseen_game", elapsed), []).tool == "skip"
assert agent.base.steps == 4 and agent.base.resets == initial_resets
agent.observe_passive(unknown, unknown.info)
agent.record_external_action(2.0, "hold ArrowRight")
agent.sync_pointer(12, 34)
assert agent.base.passive == 1 and agent.base.external == [(2.0, "hold ArrowRight")]
assert agent.base.pointer == (12, 34)

game = approved[0]
known = Obs(game)
action = agent.step(known, [])
assert action.tool == "press_key" and agent.specialist_name == game
assert agent.specialist.steps == 1 and agent.last_action.startswith(f"[specialist:{game}]")
assert agent.step(Obs(game, 1.4), []).tool == "press_key"
assert agent.specialist.steps == 2
agent.reset_game()
assert agent.specialist is None and agent.game_key is None and agent.base.resets >= 2

# Description fallback works when game_id is absent or changed.
desc_obs = Obs("", 0.5)
patterns = namespace["SPECIALIST_PATTERNS"][0][2]
desc_obs.info["description"] = patterns[-1]
assert agent.step(desc_obs, []).tool == "press_key"
assert agent.specialist_name == approved[0]

# A specialist exception must fail closed to the exact v42 base path.
class BrokenSpecialist(FakeSpecialist):
    def step(self, obs, tools):
        raise RuntimeError("synthetic specialist failure")

namespace[namespace["SPECIALIST_PATTERNS"][0][1]] = BrokenSpecialist
agent.reset_game()
before = agent.base.steps
assert agent.step(Obs(approved[0], 0.2), []).tool == "skip"
assert agent.base.steps == before + 1 and agent.specialist is None
resets_after_failure = agent.base.resets
assert agent.step(Obs(approved[0], 0.4), []).tool == "skip"
assert agent.base.steps == before + 2 and agent.base.resets == resets_after_failure

print("PASS: v43 router compiles, preserves wrapper interface, routes approved games, resets safely, and falls back on error")
