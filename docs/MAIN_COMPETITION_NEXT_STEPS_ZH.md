BEAR：论文截止后，主赛参与与下一步

## 2026-11-30 主赛交接

已在线核对 Kaggle API。账号已报名，主赛截止于 2026-12-02 23:59 UTC，即巴黎时间 12 月 3 日 00:59、北京时间 12 月 3 日 07:59。每日最多提交一次。

| 提交编号 | 版本 | 状态 | 公开分 |
| --- | --- | --- | --- |
| 58330973 | 31B 固定流程 | COMPLETE | 0.13 |
| 58359851 | 31B 提前修改 | COMPLETE | 0.13 |
| 58289658 | 12B 对照 | COMPLETE | 0.05 |

两份 31B 本地 ZIP 均通过完整性检查，SHA-256 与各自的提交记录一致。若定稿，首选 31B 固定流程版 #58330973。Kaggle API 未返回最终参赛版本的勾选状态，请在 [My Submissions](https://www.kaggle.com/competitions/gemma-4-developer-agent/submissions) 页面确认。

两轮新增实验均已完成，产物身份已核验，补丁与外部测试结果仍待逐条复核。按原始运行记录，45 题配对实验的对照通过 10/45，提前修改通过 6/45。在另一轮 12 题实验中，对照通过 3/12，降低思考预算通过 1/12，关闭历史思考通过 0/12。当前证据不足以用这些实验改动替换已有 31B 提交。[45 题记录](../results/architecture_next_v3_remote/architecture_runs.json) · [12 题记录](../results/architecture_compute_v1_remote_20261118/architecture_runs.json)

### 31B 单题预算复验

2026-11-30 启动 4、5、8 分钟三组配对开发实验。使用同一批已核验资格的 23 道公开开发题，共 69 次分配。各组仅修改 `evaluation.max_time_minutes`。本地使用官方 wheel 验证三组的模型、编译、工具声明和实际配置。Kaggle 已接受私有实验版本 1，首次查询为 `RUNNING`，尚无复验成绩。[私有实验](https://www.kaggle.com/code/colinwangasia/gemma-bear-31b-paired-time-budgets) · [冻结计划](../kaggle/main_time_budget_31b_20261130/asset_hashes.json) · [启动记录](../results/main_time_budget_31b_launch_20261130.json)

5 分钟候选 SHA-256 为 `3d2020c2998c87870d2cabb621865bb028a2c2cfc1688d73e776a48c9df12e00`。[候选 ZIP](../artifacts/main_31b_fixed_timeout5_20261130/submission.zip)

收集器轮询到终态，下载后核对冻结产物并触发初步分析。下列命令也可手动运行。分析包含通过数、空补丁、超时、首个源码编辑和 120 题总耗时估计，并核对 Kaggle 挂载的题库哈希。评测器会把各组的限时告知模型，因此结果包含模型对不同限时的行为响应。逐条核对补丁与独立测试结果后，加 `--review <路径>` 读取绑定原始文件哈希的复核记录。正式候选至少比 4 分钟组多通过 2 题，且总耗时估计的 95 分位数低于 12 小时。复验结果齐备前以 #58330973 为已有评分版本。[收集日志](../results/main_time_budget_31b_watcher_20261130.log)

```bash
.venv/bin/python scripts/analyze_main_time_budget.py \
  results/main_time_budget_31b_remote_20261130 \
  --output results/main_time_budget_31b_preliminary_20261130.json
```

最终复核结果已绑定 69 次运行的原始结果和轨迹哈希。4 分钟组通过 12/23，5 分钟组通过 10/23，8 分钟组通过 11/23。5 分钟组相对 4 分钟组为 0 个独有通过、2 个对照独有通过。8 分钟组为 0 个独有通过、1 个对照独有通过。120 题串行耗时的 bootstrap 95 分位数分别约为 7.48、8.77、11.05 小时，均低于 12 小时，但更长预算没有增加通过数。[最终分析](../results/main_time_budget_31b_final_analysis_20261201.json) · [逐条复核](../results/main_time_budget_31b_review_20261201.json)

因此 5 分钟和 8 分钟候选均不上传。继续保留已评分的 31B 固定流程 #58330973（公开分 0.13）。Kaggle API 当前没有返回最终两个选中版本字段，需在登录后的 My Submissions 页面确认自动选择结果。

## 2026-11-12 历史计划

核对：2026-11-12 23:55 UTC。主赛官方 API：已报名，最终截止 2026-12-02 23:59 UTC（北京时间 12 月 3 日 07:59），当前每天最多 1 次提交。
官方：https://www.kaggle.com/competitions/gemma-4-developer-agent

仍可竞争：
1. 主赛总排名奖金：第一 37,000 美元、第二 18,000、第三 10,000。按独立测试接受的补丁比例评分。
2. Small Model Development：10,000 美元。基座必须为 E2B/E4B；必须属于团队最终选择的两份提交之一；同时有资格竞争总排名奖金。这是主赛附加奖，不是另写一篇论文。

Paper Track 的 Overall Best Paper、Best New Resource、Best New Application 属于同一论文赛道。截止后不能将已有项目作为新的论文参赛提交；确认现有 Writeup 已正式 Submit。GitHub 公开本身不等于 Kaggle 正式投稿。

主赛报名及合队截止 11 月 25 日 23:59 UTC（北京时间 11 月 26 日 07:59）；当前账号已报名，无须重复加入。

已核对的项目状态：
- 23 题两个 GPU 分片已经完成并下载，48+44=92 次分配。
- 冻结资产、环境和全部分配的原始结果/轨迹文件已核对匹配。
- 已合并到 data/architecture_reserved23_v1。尚未完成统一补丁/测试人工审阅，不能提前宣称新方案领先。
- 新契约开发 GPU 启动请求被“每周30小时配额已用尽”拒绝，未执行。预算因子实验两个启动窗口均未获准启动；不能视为已完成结果。
- artifacts/submission.zip 是早期 E4B 原型，不是已验证的最终竞争性提交。

建议执行顺序：
1. 完整审阅 92 次原始补丁、轨迹、外部测试；保留失败和受保护测试修改记录。报告 compact-minus-fixed 主对比、其他对照、配对不确定性和实际耗时。不得只选有利任务。
2. 选择固定预算下实际表现最好的已验证流程。新方案无收益就使用表现更好的对照；先保证补丁通过率。
3. 在官方离线环境检查主赛 ZIP：根目录 agent.yaml、合法工具、相同基座、可选 eval_config.yaml，以及完整12小时执行预算。开发 subprocess 结果不等同官方排行榜。
4. 完成第一份正式主赛包及真实排行榜提交，保存 ZIP 哈希、环境、官方状态和分数。每日仅1次，不用来提交未经检查的包。
5. 配额恢复后，围绕测得的瓶颈做一项受控改进。先定位/修复/验证/超时归因；不要同时改变多个组件。LoRA 在有高质量数据与对照收益后再做。
6. 独立优化 E4B 版本。最终是否将小模型放入两份最终提交，由实际成绩和奖金策略决定；E4B 提交可同时参与总排名。
7. 11月底冻结候选并做完整运行检查；12月1日前后准备最终提交，留出评分排队和故障缓冲。

最优先工作：完成已有 23 题对照审阅，得到可信的主赛候选选择依据。当前不承诺新架构优势或获奖。
