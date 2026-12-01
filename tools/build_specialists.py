"""Build v43: v42 plus only explicitly selected, remote-validated game specialists.

Example:
  python build_gga_v43_specialists.py --games bittrip
  python build_gga_v43_specialists.py --games bittrip,stay_off_the_line,super_section

The router is inserted after ControllerAgent and selected as MODEL_AGENT. Unknown
games keep the exact v42 path. Fallback routes directly through ControllerAgent.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "package_v42/submission.ipynb"
OUT = ROOT / "package_v43"
NOTEBOOK = OUT / "submission.ipynb"

SPECS = {
    "bittrip": {
        "file": ROOT / "agents/bittrip_specialist.py",
        "class": "BitTripSpecialist",
        "patterns": ("bittrip", "bit trip"),
    },
    "stay_off_the_line": {
        "file": ROOT / "agents/stay_off_line_specialist.py",
        "class": "StayOffLineSpecialist",
        "patterns": ("stay_off_the_line", "stay off the line", "stay offline"),
    },
}


def source(cell):
    return "".join(cell.get("source", []))


def build_router(games):
    chunks = [
        "# GGA v43: remote-validated specialists; exact v42 ControllerAgent fallback.\n"
        "# Specialist policies are embedded so the submission has no extra file dependency.\n"
    ]
    mapping = []
    for game in games:
        spec = SPECS[game]
        text = spec["file"].read_text(encoding="utf-8")
        text, count = re.subn(r"(?m)^class Agent\s*:", f"class {spec['class']}:", text, count=1)
        if count != 1:
            raise ValueError(f"{game}: expected one Agent class, got {count}")
        chunks.append(f"\n# ---- {game} ----\n{text}\n")
        mapping.append((game, spec["class"], spec["patterns"]))
    chunks.append('''

SPECIALIST_PATTERNS = ''' + repr(mapping) + '''


class SpecialistAgent:
    """Route only known validated games; preserve the complete v42 fallback."""

    def __init__(self):
        self.base = ControllerAgent()
        self.specialist = None
        self.specialist_name = None
        self.game_key = None
        self.last_elapsed = float("inf")
        self.last_action = "none"
        self.thought_s = 0.0

    def reset_game(self):
        self.base.reset_game()
        self.specialist = None
        self.specialist_name = None
        self.game_key = None
        self.last_elapsed = float("inf")
        self.last_action = "none"

    def new_game(self):
        self.reset_game()

    def observe_passive(self, obs, info=None):
        if hasattr(self.base, "observe_passive"):
            self.base.observe_passive(obs, info)

    def record_external_action(self, el, cmd):
        if hasattr(self.base, "record_external_action"):
            self.base.record_external_action(el, cmd)
        elif hasattr(self.base, "log"):
            self.base.log.append({"t": float(el or 0.0), "cmd": str(cmd)[:90],
                                  "change": None, "key": None})

    def sync_pointer(self, px, py):
        if hasattr(self.base, "sync_pointer"):
            self.base.sync_pointer(px, py)

    def _select(self, obs):
        info = getattr(obs, "info", None) or {}
        gid = str(info.get("game_id") or "").lower()
        text = " ".join(str(info.get(k) or "") for k in ("title", "description", "controls")).lower()
        for game, class_name, patterns in SPECIALIST_PATTERNS:
            if gid == game or any(pattern in text for pattern in patterns):
                return game, class_name
        return None, None

    def step(self, obs, tools):
        t0 = time.time()
        el = float(getattr(obs, "elapsed_s", 0.0) or 0.0)
        game, class_name = self._select(obs)
        if (game != self.game_key or el < self.last_elapsed - 0.5):
            self.base.reset_game()
            self.game_key = game
            self.specialist = globals()[class_name]() if class_name else None
            self.specialist_name = game
        self.last_elapsed = el
        if self.specialist is not None:
            try:
                action = self.specialist.step(obs, tools)
                self.last_action = f"[specialist:{self.specialist_name}] {action.tool} {action.params}"
                self.thought_s = time.time() - t0
                return action
            except Exception as error:
                print("specialist error; falling back to v42:", self.specialist_name, repr(error)[:240])
                self.specialist = None
                # Keep game_key unchanged so a broken specialist is not retried
                # and the v42 base is not reset on every subsequent step.
        action = self.base.step(obs, tools)
        self.last_action = getattr(self.base, "last_action", self.last_action)
        self.thought_s = getattr(self.base, "thought_s", time.time() - t0)
        return action
''')
    return "\n".join(chunks)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--games", required=True, help="comma-separated approved specialist keys")
    args = parser.parse_args()
    games = [g.strip() for g in args.games.split(",") if g.strip()]
    unknown = [g for g in games if g not in SPECS]
    if unknown or not games:
        raise ValueError(f"unknown or empty specialist selection: {unknown or games}")

    notebook = json.loads(BASE.read_text(encoding="utf-8"))
    controller_indices = [i for i, c in enumerate(notebook["cells"])
                          if c.get("cell_type") == "code" and "class ControllerAgent" in source(c)]
    if len(controller_indices) != 1:
        raise ValueError(f"expected one controller cell, got {controller_indices}")
    router = {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {"tags": ["gga-v43-specialists"]},
        "outputs": [],
        "source": build_router(games).splitlines(keepends=True),
    }
    notebook["cells"].insert(controller_indices[0] + 1, router)

    replacements = 0
    for cell in notebook["cells"]:
        if cell.get("cell_type") != "code":
            continue
        text = source(cell)
        if "MODEL_AGENT = ControllerAgent" in text:
            if text.count("MODEL_AGENT = ControllerAgent") != 1:
                raise ValueError("MODEL_AGENT anchor is not unique")
            text = text.replace("MODEL_AGENT = ControllerAgent", "MODEL_AGENT = SpecialistAgent", 1)
            cell["source"] = text.splitlines(keepends=True)
            cell["execution_count"] = None
            cell["outputs"] = []
            replacements += 1
    if replacements != 1:
        raise ValueError(f"expected one MODEL_AGENT replacement, got {replacements}")

    OUT.mkdir(parents=True, exist_ok=True)
    NOTEBOOK.write_text(json.dumps(notebook, ensure_ascii=False, indent=1), encoding="utf-8")
    metadata = json.loads((ROOT / "package_v42/kernel-metadata.json").read_text(encoding="utf-8"))
    metadata["id"] = "local/gga-v43-validated-specialists"
    metadata["title"] = "GGA v43 validated specialists"
    (OUT / "kernel-metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    code = [source(c) for c in notebook["cells"] if c.get("cell_type") == "code"]
    digest = hashlib.sha256(json.dumps(code, ensure_ascii=False).encode()).hexdigest()
    print(json.dumps({"output": str(NOTEBOOK), "code_sha256": digest,
                      "code_cells": len(code), "games": games,
                      "single_lever": "route remote-validated specialists; exact v42 fallback"}))


if __name__ == "__main__":
    main()
