# BEAR · 预算约束下的仓库修复研究

BEAR 是一套用于研究代码修复 Agent 的 Python 工具和评测流程。它将源码定位、补丁生成、验证和提交放在同一任务预算内，记录时间和工具调用究竟消耗在哪里，再用独立测试判断补丁是否解决问题。项目面向 [Google Gemma 4 Developer Agent Competition](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview) 的离线运行环境，也提供可在本地独立执行的审计和检查诊断工具。

截至 2026 年 12 月 4 日，主赛和论文赛道的提交窗口均已结束。31B 固定流程与提前修改版本已完成主赛评分，最高公开分为 **0.13**。本仓库的配对开发实验与 Kaggle 榜单分数分别记录。论文赛道的历史材料见 [v6 稿件](revisions/20261112_v6/kaggle_writeup.md)，正式 Writeup 提交状态以 Kaggle 页面为准。

## 架构与数据流

```mermaid
flowchart LR
    Data["Kaggle 任务、快照和代码图"] --> Audit["数据审计与任务资格核验"]
    Plan["冻结任务、策略与预算"] --> Build["构建 Agent ZIP"]
    Agent["ADK YAML、提示词与 BEAR Skill"] --> Build
    Audit --> Run["离线评测运行器"]
    Build --> Run
    Model["本地 Gemma 4 推理服务"] <--> Run
    Run --> Workspace["修复环境：定位、修改、局部检查"]
    Workspace --> Patch["工作区补丁"]
    Patch --> Verify["独立环境与外部测试"]
    Run --> Trace["工具与时间轨迹"]
    Verify --> Report["哈希核验、结果复核与配对分析"]
    Trace --> Report
```

| 层 | 职责与实现 |
| --- | --- |
| 数据与资格核验 | 对官方任务和代码图做模块覆盖与检索审计。可评分任务要求空补丁控制失败、公开参考补丁通过，以及验证过程使用工作区源码。[审计入口](scripts/audit_evidence.py) · [资格判定](scripts/qualify_pilot.py) |
| Agent 与工具 | YAML 声明模型、提示词、原生工具与预算。BEAR Skill 对当前仓库做词法与 Python AST 检索，依据剩余时间、动作成本先验和工作区差异指纹给出启发式建议。固定流程使用相同工具，按提示词完成定位、编辑、验证和提交。[Agent 配置](submission/agent.yaml) · [Skill 实现](submission/skills/bear-tools/scripts/bear.py) |
| 推理与验证 | Kaggle 运行器通过 Google ADK 和官方 `swegemma` harness 构建任务环境，使用 vLLM 在离线环境服务 Gemma 4。Agent 可执行局部检查，独立验证环境应用补丁并运行外部测试。开发评测采用 subprocess 后端，官方主赛配置见赛事文档。[运行器](kaggle/run_architecture.py) · [运行环境与复现](docs/ARCHITECTURE_REPRODUCTION.md) |
| 证据与统计 | 保存补丁、测试输出、ATIF 轨迹及资产哈希，区分超时、空补丁、测试拒绝和环境异常。配对实验在同一题上比较策略，31B 预算实验按仓库分层估算 120 题串行耗时。[产物核验](scripts/check_architecture_identity.py) · [预算分析](scripts/analyze_main_time_budget.py) |
| 检查诊断 | `bearcheck` 可对照工作区和 Git HEAD 执行同一检查，记录调用、断言和源码版本。断言契约仅覆盖有限的语法形式，诊断结果中的机械证据由外部测试或人工复核补充。[工具与 API](docs/BEARCHECK_PACKAGE.md) |

项目采用 Python 命令行、YAML 配置、JSON/JSONL 记录及 ZIP 交付格式。Kaggle 阶段使用平台提供的模型、数据和沙箱，不涉及独立 Web 服务、数据库或生产部署。

## 快速开始

以下命令从仓库根目录执行。证据审计与诊断示例需要 Python 3.10+ 和 Git，可在没有 Kaggle 凭证、GPU 或官方任务文件的环境运行。

```bash
python3 -m unittest discover -s tests -p 'test_evidence_audit.py' -v
python3 scripts/verify_results.py
python3 examples/assertion_contract_demo.py
```

生成候选 Agent ZIP。解包后，`agent.yaml` 与 `eval_config.yaml` 位于根目录。默认模板声明 Gemma 4 E4B，已评分的主赛固定流程使用 31B。

```bash
python3 scripts/build_submission.py --policy fixed --output artifacts/local_fixed
unzip -t artifacts/local_fixed.zip
```

生成独立的 `bearcheck` 源码包并运行 CLI 帮助。执行自定义检查时，检查脚本会以调用者权限运行，应使用可信脚本及独立的工作区。

```bash
python3 scripts/build_bearcheck_package.py --output /tmp/bearcheck-local.zip
bearcheck_dir="$(mktemp -d)"
unzip -q /tmp/bearcheck-local.zip -d "$bearcheck_dir"
(cd "$bearcheck_dir" && python3 -m bearcheck --help)
```

## 复现与测试

- **本地验证。** `python3 scripts/verify_results.py` 从随仓库提供的派生数据复算论文统计。测试覆盖检索、断言契约、源码路径约束、Agent 包结构、ADK 编译和配对分析。完整测试使用 Python 3.12、官方 `adk-submission` 0.2.13、`google-adk` 1.36.1、PyYAML、jsonschema 及其依赖。部分回归测试还读取原实验记录和任务清单，需要先取得相应归档与官方数据。运行命令为 `python -m unittest discover -s tests -v`。[依赖与验证方法](docs/ARCHITECTURE_REPRODUCTION.md)
- **从原始数据复算。** 在安装 `kagglesdk` 且有赛事数据访问权限的环境运行下载脚本。认证读取环境变量 `KAGGLE_API_TOKEN` 或本机 `~/.kaggle/access_token`。下载脚本默认写入 `data/official/`。[数据入口](scripts/fetch_competition.py) · [来源与许可](docs/SOURCES.md)

```bash
python3 scripts/fetch_competition.py
python3 scripts/fetch_competition.py --download tasks.jsonl HARNESS_README.md
python3 scripts/fetch_competition.py --group graphs
python3 scripts/audit_evidence.py
python3 scripts/verify_results.py
```

完整快照符号覆盖复算还需要通过同一下载入口获取 `snapshots/httpx_3672.tgz` 和 `snapshots/fastapi_14479.tgz`，再分别执行 `python3 scripts/audit_snapshot.py` 和 `python3 scripts/audit_snapshot.py --instance-id fastapi_14479`。

- **Kaggle 历史评测运行方式。** 冻结配置和文件哈希后，通过官方 wheel、模型挂载、数据集和依赖缓存启动私有离线运行。先核对编译和实际生效的预算，再运行资格已通过的任务。读取平台回执中的实际实验地址，收集终态产物并检查文件、环境和题库哈希。官方阶段的算力、赛事数据访问和评测可用性受 Kaggle 管理。[离线复现说明](docs/PILOT.md) · [31B 评测配置](scripts/stage_main_time_budget.py)

## 结果与局限

| 范围 | 已观察到的结果 |
| --- | --- |
| 官方主赛公榜 | 12B 基准 **0.05**，两份 31B 提交均为 **0.13**。 |
| 12B 保留题配对评测 | 23 题上固定流程、官方提示词适配和保留历史的两阶段流程均为 **9/23**，压缩历史的两阶段流程为 **8/23**。 |
| 31B 预算配对评测 | 23 道公开开发题，每题 4、5、8 分钟分别通过 **12/23、10/23、11/23**。两份延时版本均未达到预设提升门槛。按本地开发轨迹模拟，120 题总时长的 95 分位数约为 **7.48、8.77、11.05 小时**，实际评分环境的耗时仍取决于隐藏题与平台。 |
| 检索审计 | 129 题中，问题文本 BM25 前十检索命中参考补丁修改模块 **85/129**。该指标衡量定位覆盖。 |

结果来源见 [12B 保留题报告](revisions/20261117_v7/research_update.md)、[31B 复核结果](results/main_time_budget_31b_final_analysis_20261201.json) 和 [主赛交接](docs/MAIN_COMPETITION_NEXT_STEPS_ZH.md)。

预算建议器采用手工先验，最早六次 BEAR 运行均未调用它。现有结果尚未证明 BEAR 提高修复通过率。配对实验的题量、仓库覆盖与种子数量有限，外推要另行验证。断言检查可诊断部分执行证据，在真实检查回放中经常弃权。当前未训练 LoRA，跨任务预算调度仍是后续研究方向。

## 目录与许可

| 目录 | 内容 |
| --- | --- |
| `submission/` | Agent YAML、采样预算、提示词和原生 Skill |
| `architecture/`、`resources/`、`examples/` | 运行与诊断原型、`bearcheck` 包骨架和通用示例 |
| `configs/`、`scripts/`、`kaggle/` | 冻结实验计划、构建与分析脚本、离线评测源代码 |
| `tests/`、`results/` | 测试与可共享的派生审计记录 |
| `docs/`、`manuscript/`、`revisions/` | 技术说明、论文源稿和历史快照 |

提交流程或评测变更时，报告配置、样本、运行版本和独立测试结果，保留失败项与原始分母。使用通用 fixture 覆盖可复现的代码行为，官方数据与运行归档按其资料条款获取。

原创代码、派生研究记录和论文材料采用 Apache-2.0。官方数据、模型和第三方依赖保留各自的许可。[LICENSE](LICENSE) · [第三方声明](THIRD_PARTY_NOTICES.md)
