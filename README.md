# 鼎丰 AI 中台（Antigravity 跨机便携版 · 方案 A）

从 Gemini 网页版《鼎丰经营中台战略探讨》（131 轮）与《灵犀管理中台》（82 轮）两个核心对话，结合 Google Drive 云盘全部 47 份原表及本地大表完整迁移与结构化整合。已升级为 **Antigravity 工作区自包含架构**（`AGENTS.md` + `.agents/skills/` + 相对路径 + 方案 A 双机同步）。

---

## 一、目录与硬隔离架构

| 路径 | 隔离域 / 角色 | 同步归属 | 说明 |
|---|---|---|---|
| `AGENTS.md` | **中台宪法（Rules）** | Git 私有库 | 进入工作区自动生效：鼎丰/灵犀硬隔离、防失真红线、相对路径与安全规范 |
| `.agents/skills/` | **4 大业务 Skill** | Git 私有库 | 随仓库跨机自动生效（优先级高于本机全局配置），已全部去硬编码路径 |
| `mindmap/鼎丰AI中台-开发运营总纲思维导图-v2.md` | 顶层总纲 | Git 私有库 | **唯一真相源**（42 节点）；修改后运行 `python mindmap/build_mindmap.py` 刷新 HTML |
| `docs/` | 方法论与全景字典 | Git 私有库 | 六类信息标准 v2.0、亚声威格 8 铁律/5 盲区与全文、灵犀欧站速查卡、[云盘原表全景整合字典](docs/云盘原表全景整合字典.md) |
| `data/benchmarks/` | 集团统计基准 | Git 私有库 | 亚杰 246 父体 19 类目退货率基准（CSV）、选品审核上传模板 CSV |
| `data/radar_dictionaries/` | 开发词典库 | Git 私有库 | 创新方向 checklist 1.1（16 张 ABA 词表 CSV）+ 亚声威格 432 品牌库 CSV |
| `data/dingfeng_exclusive/` | **鼎丰硬隔离** | Git 私有库 | 全 13 款赛狐实时回填与毛利 CSV、OP-01~OP-18 机会池 CSV、选品样板 CSV |
| `data/lingxi_exclusive/` | **灵犀硬隔离** | Git 私有库 | 全四店 56 款 v2.0 控制塔 CSV、美站 L/S 与欧站毛利 CSV、飞书只读快照 |
| `tools/` | 脚本与同步工具 | Git 私有库 | 数据解析、工作簿生成、飞书只读查询（`feishu_bitable.py`）、一键同步脚本（`sync_zhongtai.ps1`） |
| `data/drive/` | 云盘原件库（~60 MB） | **Google Drive** | 47 份原始大表，已由 `.gitignore` 排除，不进 Git |
| `output/` | 交付输出目录 | **Google Drive** | 生成的 Excel 交付件，交付后上传云盘归档，已由 `.gitignore` 排除 |

---

## 二、工作区生效的 4 个核心 Skill（`.agents/skills/`）

1. `dingfeng-dev-radar`：开发前段 · 50/50 双雷达机会探测 · 单件性价比 8折/6折预筛铁律
2. `dingfeng-jewelry-selection-v2`：选品 2.1 · Kill List 1.0 · T1–T6 动态退货标签 · 单位经济压测
3. `six-info-ops-diagnostic`：六类信息诊断 v2.0 · 本品归因纯度（<50% 标红）· 精准顶部 CTR（<5%）· 双向版位套利（鼎丰/灵犀物理隔离）
4. `dingfeng-amazon-ops-review`：鼎丰周期运营复盘 · 3-Gate 体检 · 前置 D 列单变量动作卡控制塔工作簿

---

## 三、本机私有配置（绝不入库 · 每台电脑仅配一次）

所有远程 MCP 均为 Streamable HTTP 服务，换电脑无需编译本地二进制，只需在目标电脑的 `~/.gemini/config/` 下放置两份私有配置：

1. **MCP 服务配置**：将根目录模板 `mcp_config.example.json` 复制为 `~/.gemini/config/mcp_config.json`，填入 4 个真实密钥：
   - `sellfox-dingfeng`（鼎丰 7 店专用）
   - `sellfox-lingxi`（灵犀 4 店及亚杰基准，严禁与鼎丰混用）
   - `sellersprite`（卖家精灵）
   - `yishu-zhongtai`（易数中台含料实采价）
2. **灵犀飞书只读配置（如使用 `tools/feishu_bitable.py`）**：将 `feishu_lingxi.example.json` 复制为 `~/.gemini/config/feishu_lingxi.json` 并填入凭证。
3. **Google Drive 插件**：在 Antigravity 插件管理中确保 `gdrive` 已登录，即可按需拉取/归档 `data/drive/` 与 `output/` 中的大表。

---

## 四、方案 A 双机初始化与日常同步手册

### 第 1 步：两台电脑安装 Git
- 安装 [Git for Windows](https://git-scm.com/download/win)（默认选项一路下一步），安装后重启 PowerShell / Antigravity。
- 在 GitHub（或 Gitee）新建一个 **Private（私有）** 空仓库（例如 `dingfeng-ai-zhongtai`，不要勾选自动生成 README 或 .gitignore）。

### 第 2 步：公司电脑首次初始化并推送（仅需执行一次）
在项目根目录打开 PowerShell，执行：
```powershell
git init -b main
git config user.name "你的名字"
git config user.email "你的邮箱"
git add -A
git status   # 确认只包含文本/CSV/脚本/Skill，不包含 data/drive/、output/ 或密钥文件
git commit -m "init: 鼎丰AI中台跨机便携版（方案A）"
git remote add origin <你的私有仓库URL>
git push -u origin main
```

### 第 3 步：家里电脑首次部署（仅需执行一次）
1. 在家里电脑任意盘符（无需一定是 `G:`，例如 `D:\work\`）克隆私有仓库：
   ```powershell
   git clone <你的私有仓库URL> dingfeng-ai-zhongtai
   ```
2. 把 `mcp_config.example.json` 复制到 `C:\Users\<你的用户名>\.gemini\config\mcp_config.json` 并填入 4 个密钥（如需飞书脚本，同理配置 `feishu_lingxi.json`）。
3. 在 Antigravity 中点击 **Projects → 打开文件夹** 选择 `dingfeng-ai-zhongtai`，`AGENTS.md` 与 4 个 Skill 会**自动生效**。
4. 原始大表与历史 Excel 直接通过 Antigravity 的 `gdrive` 插件按需读取，无需全量拷贝 60 MB 原件。

### 第 4 步：日常上下班同步（每天两条命令，或直接让 Antigravity 帮你跑）
- **开工前拉取最新状态**：
  ```powershell
  .\tools\sync_zhongtai.ps1 pull
  ```
- **收工前提交并推送**（脚本自带敏感文件拦截，防止误推密钥或锁文件）：
  ```powershell
  .\tools\sync_zhongtai.ps1 push "本周鼎丰13款复盘与OP01更新"
  ```
