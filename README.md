<p align="right">
  <a href="README_zh.md">
    <img src="https://img.shields.io/badge/Language-%E4%B8%AD%E6%96%87-blue?style=for-the-badge" alt="Switch to Chinese">
  </a>
</p>

# Generalist Gaming Agent

An independent engineering solution for the **Kaggle Generalist Gaming Agent** autonomous game-playing challenge. Reading competition-provided game instructions and continuous video frames, the agent combines a two-tier asynchronous decision architecture—a background strategy coach analyzing game mechanics and historical feedback plus a foreground millisecond-latency action executor with visual specialist routing—to play unseen real-time browser games zero-shot.

---

## Key Results & Progression

| Version & Configuration | Public LB Normalized Score | Notes |
|---|---|---|
| **All-Time Peak (`v57` series)** | **0.395** (Rank **101 / 2,026** teams, top ~5%) | Async coach + specialist controller routing; subsequent reruns average ~`0.35–0.37` |
| **Recent Robust Baselines (`v67` / `v44` / `v57-reroll`)** | `0.360` / `0.351` / `0.352` | Adds pre-freeze screen probe detection and observation-aligned feedback |
| **Initial Standalone Release Baseline** | `0.361` (Sub `59025055`) | Two-tier O1 async orchestration + automatic menu breakthrough + visual specialists |

---

## Original Two-Tier Async & Observation-Aligned Feedback Architecture

1. **Observation-Aligned Coach Feedback (`src/runtime/coach_feedback.py`, `tools/build_adaptive_submission.py`)**:
   - Records effective input actions alongside pre/post-frame visual motion magnitude (`32×20` downsampled frame difference `motion`), allowing the background coach to verify chronologically whether actions actually drove scene transitions;
   - Automatically invalidates stale advice upon scene changes (`action_is_current`) and compresses foreground action-wait padding (`deliberate` mode) under highly dynamic frames.
2. **Dynamic Predictive Item-Pickup Policy (`tools/build_asteroid_submission.py`)**:
   - Implements rigid-body inter-frame tracking (`_match` object velocity vector estimation) in `Asteroid Capitalist`, re-evaluating distances to collectibles from predicted post-turn positions to significantly improve first-6-minute resource yield and full-score stability.
3. **Two-Tier Async O1 Decision Loop & Persistent Subprocess Control Sandbox (`src/runtime/o1/`, `src/runtime/ctrl_worker.py`)**:
   - Keeps foreground `step()` at 200 ms real-time frame responsiveness, automatically clears splash menus on the opening frame, and asynchronously refreshes candidate plans upon major scene shifts or stalls.
4. **Visual & Geometric Specialist Routing (`src/agents/`, `tools/build_specialists.py`, `tests/test_specialist_router.py`)**:
   - Covers `Bit.Trip`, `Stay Off The Line`, `Asteroid`, `Blarglike`, `Cavebots`, and `Off Line`, accompanied by dependency-free synthetic unit tests for the router.

---

## Repository Structure

```text
generalist-gaming-agent/
├── src/
│   ├── agents/                        # Visual, grid-avoidance, and tracking specialist policies
│   └── runtime/
│       ├── coach_feedback.py          # Frame-action alignment & stale-advice invalidation filter
│       ├── ctrl_worker.py             # Persistent subprocess frame-control sandbox worker
│       ├── scripted_agent.py          # Local dispatch entry point
│       └── o1/                        # Async O1 orchestrator, perceptual hashing, and fast selector
├── tools/
│   ├── build_specialists.py           # Specialist routing bundle generator
│   ├── build_adaptive_submission.py   # Adaptive coach-feedback stream patch injector
│   └── build_asteroid_submission.py   # Motion-predictive pickup policy patch injector
├── tests/
│   └── test_specialist_router.py
├── requirements.txt
└── LICENSE
```

---

## Quick Start

```bash
pip install -r requirements.txt
python -m py_compile src/runtime/coach_feedback.py src/runtime/o1/o1_agent.py
```
