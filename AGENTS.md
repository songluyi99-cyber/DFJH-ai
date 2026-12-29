# 鼎丰-灵犀亚马逊开发与运营中台 · 工作区宪法（AGENTS.md）

本文件对当前工作区全目录自动生效，定义中台的最高优先级红线、目录地图与跨机协同规范。所有对话、技能与脚本必须无条件遵守。

---

## 一、两家独立公司（鼎丰 vs 灵犀）四维硬隔离铁律（最高优先级）

> **鼎丰**与**灵犀**是**两家完全独立的公司**：允许共享底层方法论、脱敏统计基准与 `.agents/skills/` 通用技能代码，但**店铺经营数据、赛狐 MCP、专属目录、飞书台账与交付报告必须彻底物理隔离，绝对互不干扰**。

| 公司实体 | 专用赛狐 MCP | 专属本地目录 | 专属外部台账 / 交付域 | 绝对禁令 |
|---|---|---|---|---|
| **鼎丰公司（Dingfeng · 美站 7 店）** | `sellfox-dingfeng` | `data/dingfeng_exclusive/` | `data/drive/02_鼎丰运营与选品输出/`、`output/鼎丰*` | **严禁**调用 `sellfox-lingxi`、读写 `data/lingxi_exclusive/` 或灵犀飞书多维表格 |
| **灵犀公司（Lingxi · 美/欧 4 店）** | `sellfox-lingxi` | `data/lingxi_exclusive/` | 灵犀飞书多维表格（`feishu_lingxi.json`）、`data/drive/03_灵犀运营管理文件输出/` | **严禁**调用 `sellfox-dingfeng`、读写 `data/dingfeng_exclusive/` 或混入鼎丰数据 |
| **共享方法论与脱敏基准** | `sellersprite`、`ss_mcp`、`yishu-zhongtai` | `.agents/skills/`、`data/benchmarks/`、`data/radar_dictionaries/`、`docs/` | 无店铺明细 | 仅共享方法论/词典/脱敏基准；严禁将两家公司经营明细合并于同一表格、飞书表或对话结论 |

- 每次执行查询、脚本或生成报告前，必须先锁定唯一目标公司（鼎丰 / 灵犀），**绝不**在同一份工作簿、行动卡、飞书表或汇报中混用两家公司的经营结果。
- 修改或升级业务技能时，必须通过 `python tools/build_skills.py`（或直接编辑 `.agents/skills/`）同步更新工作区 `.agents/skills/`，保证双机通过 Git 永远共享同一份最新技能。
- **线上广告只读默认**：涉及赛狐广告写工具（改预算、改出价、批量否词等），必须先列出完整变更清单并获得用户明确确认后才可执行。

---

## 二、业务与数据防失真硬规则

1. **贵金属实采价**：查询 `yishu-zhongtai` 或成本表时，925 银/贵金属 SKU 必须取**含料全价**，严禁用加工费（工费）替代。
2. **广告归因成熟期**：广告效果评估与优化决策默认剔除最近 2 天（T-0 / T-1 归因延迟窗口），优先使用成熟 7 天/30 天口径，并核验**本品归因纯度**（本品广告单占比 < 50% 标红）。
3. **动态退货闸门**：严禁一刀切使用 15% 退货红线；必须按 `data/benchmarks/退货率与经营约束基准表_v1.0/` 的二级类目动态红线及 T1–T6 高退货标签评估。
4. **单件性价比预筛铁律**：开发/选品定价必须换算为同材质单件价对标首页主力竞品（常规竞争 ≤ 0.80×，强竞争 ≤ 0.60×），不达标则重构规格或直接 KILL。
5. **单变量动作纪律**：同一链接同一周期只改一个核心变量，冻结其余杠杆，输出带 7/14 天可证伪 KPI 的动作卡。
6. **确定性计算脚本化**：毛利压测、退货闸门、Excel 交付表生成与脑图构建优先通过 `tools/*.py` 或 `mindmap/build_mindmap.py` 执行，不依赖口算。

---

## 三、目录地图与唯一真相源

> 所有路径一律使用**工作区相对路径**，严禁在文档、Skill 或脚本中硬编码盘符（如 `G:\`）或本机用户名路径（如 `C:\Users\Administrator\`）。

| 路径 | 角色 | Git 纳入 |
|---|---|---|
| `mindmap/鼎丰AI中台-开发运营总纲思维导图-v2.md` | **顶层总纲唯一真相源**（修改后运行 `python mindmap/build_mindmap.py` 刷新 HTML） | 是 |
| `.agents/skills/` | 4 大核心业务 Skill（随仓库同步，优先于本机全局配置） | 是 |
| `docs/` | 方法论库与 [云盘原表全景整合字典](docs/云盘原表全景整合字典.md) | 是 |
| `data/benchmarks/` | 集团二级类目退货率基准（246 父体 19 类目）与上传模板 CSV | 是 |
| `data/radar_dictionaries/` | 15 轴创新方向 checklist 1.1（16 张 ABA 词表）与亚声威格 432 品牌库 | 是 |
| `data/dingfeng_exclusive/` | 鼎丰专属结构化 CSV 基线与机会池 | 是 |
| `data/lingxi_exclusive/` | 灵犀专属结构化 CSV 基线（美站/欧站分离，USD/EUR 分账） | 是 |
| `tools/` | 数据解析、选品表生成、飞书只读拉取与同步脚本 | 是 |
| `data/drive/` | Google Drive 原始大表归档（~60 MB，本地按需留存） | **否**（云盘管理） |
| `output/` | 生成的 Excel 交付件（交付后可归档至 Google Drive） | **否**（云盘管理） |

---

## 四、业务技能路由（`.agents/skills/`）

- **前端开发机会探测 / 50/50 双雷达 / 亚声威格拆解** → `dingfeng-dev-radar`
- **饰品选品 2.1 评审 / Kill List 1.0 / T1–T6 退货与单位经济压测** → `dingfeng-jewelry-selection-v2`
- **六类信息诊断 v2.0 / 归因纯度 / 顶部 CTR 与双向版位套利（鼎丰 & 灵犀通用）** → `six-info-ops-diagnostic`
- **鼎丰周期运营复盘 / 3-Gate 体检 / 前置 D 列控制塔 Excel 生成** → `dingfeng-amazon-ops-review`

---

## 五、安全与双机同步纪律（方案 A：Git 私有库 + 云盘大表）

- **密钥隔离**：所有 API Key / Token 仅存于本机 `~/.gemini/config/mcp_config.json` 与 `~/.gemini/config/feishu_lingxi.json`（参见根目录脱敏模板 `mcp_config.example.json`），**严禁**写入仓库文件、脚本、工作簿或对话输出。
- **结论落盘，不靠聊天记录**：Antigravity 对话历史存于本机；每轮有效复盘、选品结论或规则升级必须沉淀回 `docs/`、`data/*.csv` 或总纲 `.md`，并推送至私有 Git 仓库以同步另一台电脑。
