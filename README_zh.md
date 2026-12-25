<p align="right">
  <a href="README.md">
    <img src="https://img.shields.io/badge/Language-English-blue?style=for-the-badge" alt="Switch to English">
  </a>
</p>

# 通用实时游戏智能体（Generalist Gaming Agent）

**Kaggle Generalist Gaming Agent** 自主游戏智能体挑战赛的独立工程实现。智能体读取比赛提供的游戏说明与连续游戏画面帧，通过双层异步决策体系（后台策略教练分析游戏机制与历史反馈 + 前台毫秒级动作执行与视觉专项路由）在零样本未见过实时浏览器小游戏中完成实时操控。

---

## 核心成绩与演进

| 版本与配置 | 公开榜标准分 | 说明 |
|---|---|---|
| **历史最高峰值（`v57` 系列）** | **0.395**（第 **101 / 2,026** 队，约前 5%） | 异步教练 + 专项控制器协同路由，后续重测均值约 `0.35–0.37` |
| **近期稳健对照（`v67` / `v44` / `v57-reroll`）** | `0.360` / `0.351` / `0.352` | 引入冻结屏幕前探针检测与观测对齐反馈机制 |
| **初代独立发布基线** | `0.361`（Sub `59025055`） | 双层 O1 异步编排 + 菜单自动突破 + 专项视觉策略 |

---

## 原创双层异步与实时反馈对齐架构

1. **观测对齐教练反馈机制（`src/runtime/coach_feedback.py`、`tools/build_adaptive_submission.py`）**：
   - 记录实际生效输入动作与其前后帧视觉运动幅度（`32×20` 降采样差分 `motion`），后台教练按时间先后核查操作是否真正推动场景变化；
   - 当场景发生切换时自动使过时建议失效（`action_is_current`），并在高度动态画面下压缩前台动作等待填充时间（`deliberate` 模式）。
2. **动态预测性道具拾取策略（`tools/build_asteroid_submission.py`）**：
   - 在 `Asteroid Capitalist` 中建立刚体帧间运动配对追踪（`_match` 估计物体速度矢量），基于候选转向后的预测位置重估与道具距离，显著提升前 6 分钟资源获取速率与满分解出稳定性。
3. **双层异步 O1 决策与持久子进程控制沙箱（`src/runtime/o1/`、`src/runtime/ctrl_worker.py`）**：
   - 前台 `step()` 保持 200 ms 实时帧响应，首帧自动破除开屏菜单并在画面显著改变或停滞时异步刷新候选规划。
4. **视觉与几何专项策略路由（`src/agents/`、`tools/build_specialists.py`、`tests/test_specialist_router.py`）**：
   - 覆盖 `Bit.Trip`、`Stay Off The Line`、`Asteroid`、`Blarglike`、`Cavebots` 及 `Off Line`，附带无外部依赖的路由器合成单元测试。

---

## 仓库结构

```text
generalist-gaming-agent/
├── src/
│   ├── agents/                        # 专项视觉、网格避障与追踪策略
│   └── runtime/
│       ├── coach_feedback.py          # 观测帧-动作对齐与过时指令失效过滤器
│       ├── ctrl_worker.py             # 持久子进程帧控沙箱 Worker
│       ├── scripted_agent.py          # 本地调度入口
│       └── o1/                        # 异步 O1 编排器、感知指纹与快选器
├── tools/
│   ├── build_specialists.py           # 专项路由包生成器
│   ├── build_adaptive_submission.py   # 自适应教练反馈流补丁注入器
│   └── build_asteroid_submission.py   # 运动预测拾取策略补丁注入器
├── tests/
│   └── test_specialist_router.py
├── requirements.txt
└── LICENSE
```

---

## 快速开始

```bash
pip install -r requirements.txt
python -m py_compile src/runtime/coach_feedback.py src/runtime/o1/o1_agent.py
```
