---
name: dingfeng-amazon-ops-review
description: "Run Dingfeng's recurring US Amazon operational review and generate the standardized Excel control tower workbook following the Six-Information-Sources Input Standard (v2.0) and Five-Step Compounding Loop. Use whenever the user asks for weekly or periodic Dingfeng operations review, ASIN or listing operational analysis, Sellfox and SellerSprite data sync, Six-Information-Sources backfill, 3-Gate health check, Top-of-Search CTR diagnostics, or updating the Dingfeng operational analysis spreadsheet in Google Drive."
---

# dingfeng-amazon-ops-review

> **Antigravity 工作区数据底座绑定（相对路径 · 跨机便携版）**
> - 中台根目录：当前工作区根（参见 `AGENTS.md`、总纲脑图 `mindmap/`、全景文档 `docs/云盘原表全景整合字典.md`、结构化数据 `data/`、云盘原表 `data/drive/`）。
> - 总纲唯一真相源：`mindmap/鼎丰AI中台-开发运营总纲思维导图-v2.md`（修改后运行 `python mindmap/build_mindmap.py` 重建 HTML）。
> - MCP 服务严格按主体物理隔离调用：`sellfox-dingfeng`（仅鼎丰 7 店）、`sellfox-lingxi`（仅灵犀四店及亚杰基准，严禁与鼎丰混查）、`sellersprite`、`yishu-zhongtai`（贵金属必取含料全价）。密钥仅存于本机 `~/.gemini/config/mcp_config.json`。

> **本技能工作区基线路径（鼎丰硬隔离）**：
> - 最新运营控制塔原表（云盘按需同步）：`data/drive/02_鼎丰运营与选品输出/运营分析-listing管理-全13款鼎丰产品赛狐实时回填与执行清单-20261208.xlsx`
> - 毫秒级结构化 CSV（含 `01US-产品毛利` / `02US-产品毛利` / `全13款经营总览与三道闸门` / `13款六类信息全量回填`）：`data/dingfeng_exclusive/全13款赛狐实时回填与执行清单_20261208/`
> - 新生成交付件统一输出至 `output/`，确认后按需上传 Google Drive 归档。

Standardize Dingfeng's recurring US Amazon operational review by combining live Sellfox MCP internal metrics, live SellerSprite MCP storefront metrics, and Google Drive baseline templates into a formula-validated Excel workbook governed by the Six-Information-Sources Input Standard (v2.0), 3-Gate Health Check, and Five-Step Compounding Loop.

## When to Use

- The user asks to run a weekly, biweekly, or ad-hoc operational review for Dingfeng's active Amazon US products.
- The user asks to update or backfill the operational analysis spreadsheet (运营分析-listing管理) using Sellfox and SellerSprite data.
- The user wants a 3-Gate health check (unit profit, inventory safety, rating/returns), Top-of-Search exact-campaign CTR diagnostics, or multi-variant child-SKU return and stockout diagnostics.

## Six-Information-Sources Input Standard (六类信息输入标准 v2.0)

Deduplication Principle (口径去重原则):

- 竞争环境 owns competitor assortment & pricing anchors;
- 搜索与流量 owns demand pool, our ranking position, & placement-level ad traffic;
- 经营结果 owns financial & supply hard constraints.

Every information source routes directly to Exposure (曝光) / CTR (点击率) / CVR (转化率) single-variable actions and requires 14-day write-back verification.

| 模块 | 标准字段（去重单口径） | 数据来源与频率 | 主要指向动作 | AI 主导边界 vs 人工决策边界 | 缺数 / 异常触发规则 |
|---|---|---|---|---|---|
| 1. 商品事实 | 父/子ASIN、件数/对数、真实材质与牌号、尺寸/规格、标价与券/划线价、星级与评分量、面向客户人群与用途 | 店铺后台商品表、供应链材质凭证、亚马逊前台详情页（上新/改版必核；每周自动巡检） | 曝光（防属性错词）、转化率（防预期差） | AI：自动比对标题/五点/变体图与实物口径冲突，标记多变体共用文案风险；人：确认实物工艺、材质凭证、真实卖点与适用人群边界 | 标题/五点/副图任一规格冲突或评分 < 4.2，立即标红并禁扩量 |
| 2. 用户需求 | 买点、卖点、痛点、痒点、爽点；本品1–3星差评归因、退货原因分布、VOC买家之声、竞品高赞场景与社媒反馈 | 卖家后台VOC/退货报告、本品及竞品评论原文、海外社媒真实评论、优秀Listing卖点（每周退货/VOC；大改图前专项深挖） | 点击率（提炼首屏卖点）、转化率（副图/改品） | AI：按子体聚类1–3星差评与退货原因，输出痛点占比与竞品好评爽点对照；人：判断痛点属于“改图能解的认知差”还是“必须找工厂改的品控硬伤” | 30天退货件数异常或差评原文缺失，禁止直接改图或加预算 |
| 3. 竞争环境 | 核心词首页直接竞品 vs 低价替代款；整套价与同材质每件/对单价、评价量与品牌壁垒、对手流量词强度、款式新颖度 | 美国站核心词首页快照、卖家精灵单ASIN词表与页面评分（LQS）（每周核心词快照；竞品异动即时复核） | 点击率（首图区分度）、转化率（定价与锚点） | AI：自动抓首页快照，按材质/件数/用途分组计算同材质单价并标出低价替代锚点；人：判断买家为何选便宜畅销款、我方有无理由不跟价及审美取舍 | 同页直接竞品降价/断货或新爆款进前5，触发竞品复核卡 |
| 4. 搜索与流量 | 核心词月搜索量与趋势、单ASIN反查流量词/自然词数、自然观测位与首页快照位、广告位分布（顶部/其余/详情页）、精准活动搜索结果顶部（Top of Search）CTR、ABA点击与转化份额 | 亚马逊ABA周报、赛狐广告位/搜索词日报、卖家精灵反查词表（周报ABA/词表；广告位与搜索词周二/五） | 曝光（拓词/卡位/否词）、点击率（分版位诊断） | AI：监控流量词缺口、自然位异动、分版位CTR/CPA与7/14/30天否词候选；人：决定核心词卡位优先级、泛词保留与跨词族否词放行 | ABA点击份额领先但转化份额落后直接竞品 > 2pp，强制路由至页面转化排查；精准活动Top of Search CTR 显著低于同词类目均值时，直接触发主图/标题重构动作卡 |
| 5. 页面与购买 | 手机端首屏标题可读性（件数/核心规格是否被截断）、主图差异化与间距、副图逻辑顺序、变体切换对应度、Sessions与订单/Session CVR | 后台业务报告（Sessions/CVR）、手机端前台截图、主副图逐张核验（每周CVR；改版前后14天对照） | 点击率（主图/标题）、转化率（副图/视频/变体） | AI：对照同页Top竞品逐张检查主副图信息缺口（尺寸标尺、配件清单、佩戴效果）；人：审美取舍、决定首图与前3张副图表达顺序及单变量A/B测试方案 | 单次改图/改标题只动一个变量，同步冻结价格/券/主词出价对照14天 |
| 6. 经营结果 | 标价模拟广告前毛利、赛狐发货口径广告后净利率、广告费率与本品口径ACOS/CPA、退货退款率（含多变体子体退货钻取）、按近7天日销算FBA可售天数、在途交期与现金占款 | 财务毛利表（01US/02US）、赛狐利润与广告日报、FBA库存与供应链排期表（周一/周四库存；每周利润/广告闸门） | 全动作生死闸门（决定放量/降价/清仓/新品熔断） | AI：按本品归因重算ACOS/CPA、按近7天流速预警断货、校验CPA是否击穿毛利与新品45天熔断线；人：设定链接任务标签（爆款冲量/差异化利润/清仓），审批跨品/断货期例外 | CPA > 广告前毛利 或 近7天可售天数 < 补货交期 硬性拦截加预算；新品上架满45天且累计广告消耗达 $1,500 仍满足自然单 < 35% 或 CVR 不达标，触发硬熔断清仓 |

## Five-Step Compounding Loop (五步复利闭环与动作卡回写规范)

1. 选择课题：从异常指标中挑出最值钱的单一瓶颈并绑定产品任务标签（爆款/利润/清仓），明确“只解一个核心矛盾”。
2. 升级信息源：按六类规范只补该课题缺失的关键证据，严格区分单次快照、购买角标、第三方估算、ABA 与后台账，杜绝把跨品订单当本品、把广告前毛利当净利。
3. 写作验证：落笔写清判断逻辑、单变量动作、前置闸门与 14 天可证伪定量预测值（如 ABA 转化份额从 8.2% → 10%+），拒绝模糊的“优化主图/控 ACOS”。
4. 工具反馈：执行后第 7/14 天拉取赛狐/ABA 真实值回写结果，并强制标注错因分类（必选其一：缺数据 / 逻辑错 / 未执行 / 外部突变）。
5. 复利体系：经至少 2 个不同链接正例 + 1 个反例边界验证有效的经验，升级为中台自动预警规则或 SOP（如写入 Kill List 或路由引擎）。

## Execution Steps

### 1. Load Baseline and Product Scope

- Locate the latest operational workbook in Google Drive under 鼎丰AI中台/02_最新运营与选品输出 (or use local baseline CSV under `data/dingfeng_exclusive/` / a newly uploaded workbook if provided in the turn).
- Extract the active parent ASINs, main child ASINs, SKUs, and simulated pre-ad gross profit (from 01US-产品毛利 and 02US-产品毛利).
- Anchor date windows to the current date: pull the latest completed 7-day window for short-term velocity/ad efficiency and the latest 30-day window for return rate and margin stability.

### 2. Pull Live Internal Data via Sellfox MCP

- Connect to `sellfox-dingfeng` (never `sellfox-lingxi`).
- Call `sf_discover` and `sf_describe` to obtain current `contract_version` values before calling `sf_execute`, and keep at least 250ms between calls to the same endpoint.
- Query `get_shop_page_list` to confirm active US shop IDs (typically DFJH-01-US and DFJH-02-US, passed as string IDs in `shop_id_list`).
- Query `get_product_analyze_list` with `sub_type: 0` and `merge_asin: false`:
- Parent ASIN level (`dim_type: 2`) for 7-day and 30-day sales, net revenue, ad spend, ACOS, CPA, order CVR, profit, profit rate, return units, and return rate.
- Main child ASIN level (`dim_type: 1`) for live FBA available stock, inbound receiving, in-transit units, and days of cover.
- Child-SKU drilldown (`dim_type: 1`, filtered by `parentAsin`) for any multi-variant hero listing with return rate >= 15% or variant count >= 20 to isolate bleeding or stockout child ASINs.
- Query `get_sp_campaign_list` and `get_sp_ad_product_list` (`state: "enabled"`) to map each main ASIN to its live SP campaign names, daily budgets, and placement-level CTR (especially exact-match Top of Search CTR when available) so action cards cite exact campaigns.

### 3. Pull Live Storefront Data via SellerSprite MCP

- Call `sellersprite` MCP `asin_detail` (`marketplace: "US"`, `asins: [...]`, up to 20 ASINs per call) to refresh live star rating, review count, LQS, BSR, price, and estimated monthly sales.

### 4. Build the Standardized Excel Workbook

Generate the `.xlsx` workbook in `output/` (preserving historical reference sheets and the 六类信息规范 tab from the baseline) with three core analytical sheets at the front:

- 全13款经营总览与三道闸门 (Sheet 1, Executive Control Tower)
- Place a live-sync status banner and dynamic KPI summary cards (SUM, COUNTIF) at the top.
- Include dynamic Excel formulas for Ad Spend Rate (`=IF(I>0,J/I,0)`), Per-Order Ad P&L (`=IF(ISNUMBER(O),O-N,"待补")`), and the 3 Gates:
- Gate 1 (Unit Profit): Red if CPA > pre-ad GP, Yellow if CPA > 0.85 * pre-ad GP or cost missing, Green otherwise.
- Gate 2 (Inventory Safety): Red if FBA available = 0 or days < 25, Yellow if days < 45, Green otherwise.
- Gate 3 (Rating & Returns): Red if rating < 4.2 or 30d return rate >= 15% (or dynamic sub-category red line), Yellow if returns >= 100 or return rate >= 10%, Green otherwise.
- Overall Priority: P0-立即止血 (stockout, days < 10, return rate >= 20%, or CPA > GP combined with rating < 4.2 or days < 25), P1-闸门修复 (any other red/yellow profit gate), P2-稳步扩量 (healthy across gates).
- Add a clustered bar chart below the totals row comparing 7-day CPA vs Pre-Ad Simulated GP.

- 13款六类信息全量回填 (Sheet 2, Action-First Six-Info Matrix)
- Lock column order so Column D is always 单一变量优先动作卡（前置D列 · 分行执行清单） and freeze panes at E4:
- A: Original Row | B: Product & Main ASIN | C: Priority (linked via formula from Sheet 1) | D: Action Card | E: 14-Day Verifiable KPIs | F: Primary Route (曝光/CTR/CVR) | G: Core Keyword & Rank | H-M: Six Information Sources (1.商品事实, 2.用户需求, 3.竞争环境, 4.搜索与流量, 5.页面与购买, 6.经营结果) | N: Sync Status.
- Format Column D with each action item on its own line (`\n`) using numbered priority tags (e.g. `【P0-1 ...】`, `【P0-2 ...】`), naming exact Sellfox SP campaigns, daily budgets, bleeding child ASINs, and specific bid/budget/restock targets.
- Auto-size row heights generously based on wrapped line count so no text clips.

- 爆款子体退货与断码诊断 (Sheet 3, Multi-Variant Drilldown)
- List Top 12 high-return or negative-profit child ASINs for high-return parents and Top 12 sales/stockout-risk child ASINs for multi-size parents, with SKU-level actions.

- 六类信息规范 (Sheet 4, Reference Standard)
- Keep the v2.0 Six-Information-Sources standard and Five-Step Compounding Loop embedded as a reference tab so human operators and AI share identical field definitions and trigger rules.

### 5. Verify, Deliver, and Archive

- Recalculate formulas with LibreOffice (`libreoffice --headless --convert-to xlsx`) when available, verify zero formula errors (`#REF!`, `#DIV/0!`, `#VALUE!`, `#NAME?`, `#N/A`), render PNG previews of the front sheets, and visually check layout before delivery.
- Present the workbook to the user and upload the dated latest copy to Google Drive under `鼎丰AI中台/02_最新运营与选品输出` when archiving is requested.
- In chat, highlight only the highest-impact period-over-period shifts: new stockouts, ad campaigns burning cash on out-of-stock or negative-margin SKUs, bleeding child ASINs, Top-of-Search CTR anomalies, and green-light scaling opportunities.

## Gotchas

- Never execute live ad write operations without explicit approval: Sellfox MCP exposes SP/SB write tools (`edit_sp_campaign`, `edit_sp_ad_product`, `create_sp_negative_keyword_targeting`), so always present the exact change list first and wait for confirmation before modifying live ads.
- Never echo secrets: Do not print Sellfox X-MCP-Key, App Secret, or SellerSprite secret-key in chat or inside workbook cells.
- Sellfox `shop_id_list` type: Pass shop IDs as strings (`["528130", "619382"]`), not integers, and read product metrics from `row["fieldsMap"][metric]["currValue"]`.
- Single-SKU ad attribution distortion: On multi-variant parents (such as 50+ size rings), parent ad spend often lands on the hero child ASIN and makes that child look deeply negative while sibling sizes show 35%-50% profit; always evaluate profit at parent level first and use child level for return rate and size stockout checks.
