# 通用实时游戏智能体（Generalist Gaming Agent）

**Kaggle Generalist Gaming Agent** 自主游戏智能体挑战赛的独立工程实现。面向零样本未见过的实时浏览器/街机小游戏环境，结合轻量双层异步决策框架（O1 慢思考编排器 + 毫秒级快选动作器）与视觉/DOM 精准专项策略路由，实现跨游戏类型稳健游玩。

---

## 核心成绩与系统定位

- **公开榜成绩**：综合标准分 **0.361**（提交编号 `59025055`）。
- **低延迟不阻塞闭环**：快路径 `step()` 永不等待大模型远程推理解释返回，始终保持 200 ms 级实时帧响应与开屏菜单自动破局。

---

## 原创双层异步与专项路由架构

1. **双层异步 O1 决策架构（`src/runtime/o1/`）**：
   - **背景慢编排器（Orchestrator Thread）**：基于像素变化检测（`CHANGE_DISTANCE = 0.30`）与停滞超时触发（`STALL_STEPS = 15`），异步观察画面状态并动态刷新高层候选动作规划列表（`Plan`）；
   - **毫秒级快选执行器（Fast Picker + Start Step）**：首帧捕捉开局标题页特征（`Scene.ink_match`），自动尝试菜单突破键位（`Enter / Space / Click PLAY`）；进入游玩态后瞬时从规划选项中选取动作输出，杜绝推理解析阻塞游戏死亡。
2. **持久进程控制沙箱（`src/runtime/ctrl_worker.py`）**：
   - 使用长度前缀二进制协议在独立子进程中隔离维护跨帧内存状态 `mem` 与 `step(frame, t, mem)` 视觉逻辑，确保策略崩溃不影响主评估回路。
3. **视觉像素与 DOM 专项策略集群（`src/agents/`、`tools/build_specialists.py`）**：
   - 针对 `Bit.Trip` 绿色滚动走廊（视觉轮廓追踪）、`Stay Off The Line`（50×8 网格障碍动态避让）、`Asteroid` / `Blarglike` / `Cavebots`（连通域连通检测与局部威胁评估）及 `Off Line` 确定性动作流提供专项路由与完整路由器隔离单元测试（`tests/test_specialist_router.py`）。

---

## 仓库结构

```text
generalist-gaming-agent/
├── src/
│   ├── agents/                     # 多游戏专项视觉/几何/开环策略实现
│   └── runtime/
│       ├── ctrl_worker.py          # 持久化子进程控制通道 Worker
│       ├── scripted_agent.py       # 本地调度分派入口
│       └── o1/                     # 双层异步 O1 编排器、感知场景指纹与快选器
├── tools/
│   └── build_specialists.py        # 自包含专项策略路由笔记本构建脚本
├── tests/
│   └── test_specialist_router.py   # 专项路由器离线合成安全校验测试
├── requirements.txt
└── LICENSE
```

---

## 快速开始

```bash
pip install -r requirements.txt
python -m py_compile src/runtime/o1/o1_agent.py src/agents/bittrip_specialist.py
```
