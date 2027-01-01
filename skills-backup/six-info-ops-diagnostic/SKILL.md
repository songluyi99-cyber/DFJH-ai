---
name: six-info-ops-diagnostic
description: "Acquire, validate, and diagnose Amazon listings using the Six-Information-Sources Standard v2.0 (六类信息输入标准 v2.0) and Five-Step Compounding Loop. Use whenever the user asks to collect or audit the six information sources, run a listing diagnostic, check ad attribution purity, analyze placement-level CTR/ACOS arbitrage, audit multi-variant copy or dynamic sub-category returns and high-return risk tags, calculate real procurement margin (including precious metals and EU VAT), generate single-variable operational action cards, or perform Amazon operations troubleshooting for Dingfeng (鼎丰) or Lingxi (灵犀) across US and EU marketplaces."
---

# six-info-ops-diagnostic

> **Antigravity 工作区数据底座绑定（相对路径 · 跨机便携版）**
> - 中台根目录：当前工作区根（参见 `AGENTS.md`、总纲脑图 `mindmap/`、全景文档 `docs/云盘原表全景整合字典.md`、结构化数据 `data/`、云盘原表 `data/drive/`）。
> - 总纲唯一真相源：`mindmap/鼎丰AI中台-开发运营总纲思维导图-v2.md`（42 节点，修改后运行 `python mindmap/build_mindmap.py` 重建 HTML）。
> - 已配置全局 MCP 服务（严格按两家独立公司物理隔离调用）：
>   - `sellfox-dingfeng`：鼎丰公司专用赛狐 MCP（仅鼎丰 7 店，严禁与灵犀混查混出）
>   - `sellfox-lingxi`：灵犀公司/亚杰专用赛狐 MCP（仅灵犀四店及亚杰统计基准，严禁与鼎丰混查混出）
>   - `sellersprite` / `ss_mcp`：卖家精灵 MCP（`ss_mcp` 为新版主力 Streamable HTTP 服务，Python 脚本经 Windows 原生 `curl.exe`/Schannel 严格校验证书调用）
>   - `yishu-zhongtai`：易数中台 MCP（查实采价，贵金属必取含料全价而非工费）
> - 密钥仅存于本机 `~/.gemini/config/mcp_config.json`，绝不写入技能文件、脚本、工作簿或对话。

> **本技能工作区基线路径（按两家独立公司硬隔离读取 · 严禁交叉混出）**：
> - 共享退货基准（246 父体 19 类目 + 动态闸门映射 CSV）：`data/benchmarks/退货率与经营约束基准表_v1.0/`
> - 鼎丰公司专属基线与毛利 CSV：`data/dingfeng_exclusive/全13款赛狐实时回填与执行清单_20261208/`
> - 灵犀公司专属基线（四店 56 款 v2.0 + 美站 L/S 毛利 + 欧站 WMM/SZQ 毛利 CSV）：`data/lingxi_exclusive/`（欧站新人合规速查：`docs/灵犀-欧洲站运营新人速查卡片-21UK-21EU.md`）

## v3.2 运营实战与三员实盘反馈校准规范（2026-12-15 · 融合黄柳怡 + 林倩芬 + 孙子琴二轮实盘反馈 & 创始人人工标杆）

> **⚠️ 两家独立公司绝对隔离铁律（鼎丰 vs 灵犀）**：
> - **鼎丰**与**灵犀**是**两家完全独立的公司**，共用本节 v3.2–v3.5 算法规则与诊断框架，但**所有经营数据、赛狐 MCP、本地目录、飞书台账与交付报告必须物理硬隔离，绝对互不干扰**：
>   - **鼎丰任务**：仅允许调用 `sellfox-dingfeng` + 读取/输出至 `data/dingfeng_exclusive/`，**严禁调用 `sellfox-lingxi`、严禁读写 `data/lingxi_exclusive/`、严禁读写灵犀飞书多维表格/单品档案/沉淀库**。
>   - **灵犀任务**：仅允许调用 `sellfox-lingxi` + 读取/输出至 `data/lingxi_exclusive/` 及灵犀飞书台账，**严禁调用 `sellfox-dingfeng`、严禁读写 `data/dingfeng_exclusive/`**。
>   - 任何单次报告、Excel 工作簿或行动卡中**严禁混排两家公司的店铺、ASIN、利润或广告明细**。

All operational diagnostics (`six-info-ops-diagnostic`), workbook builds (`dingfeng-amazon-ops-review`), and Feishu Bitable / card pushes MUST enforce these **v3.2 hard rules (Rule 0 – Rule 8)**:

0. **产品定位前置总开关 + 新品冲量期控损分层（8 类定位差异化闸门，严禁统一标尺一刀切）**：
   - Before running any 3-Gate check or ad recommendation, bind every parent ASIN to ONE of 8 explicit lifecycle/mission tags: `① 新品冷启动(≤45d)`、`② 增长款`、`③ 爆款主推`、`④ 稳定现金牛`、`⑤ 长尾利润款`、`⑥ 节日/季节脉冲款`、`⑦ 衰退老品`、`⑧ 清库存`.
   - **新品冷启动 (≤45d) 控损分层**：New launches intentionally push volume and keyword indexing early before harvesting profit.
     - When **`FBA可售DoS ≥ 14天`** AND **`7d净亏 ≤ $150`** AND **`广告 CPA ≤ 1.3 × 广告前毛利`**: classify as **`🟡 P1-新品控损测词`** (allow controlled scaling/testing, protected by the **45-day `$1,500` cumulative ad spend + `<35%` organic share / negative net profit hard circuit breaker**).
     - Whenever **`FBA可售DoS < 14天`** (e.g., 26 units / 9 days left or 7 units / 1 day left): **hard-veto any scaling/budget hike**, immediately switch to **控流防断货（压低广泛/自动出价或卡日预算）+ 催补货/盯快递入库**!
     - Whenever **`7d净亏 > $150`** OR **`TACOS > 35%` & `CPA > 1.3 × 广告前毛利`**: escalate to **`🔴 P0-新品超损收口`**.
   - **爆款主推 / 增长款**：常规扩量要求 `FBA可售DoS ≥ 21天`（含在途 `≥ 35天`）；叠加旺季属性时，安全库存绿线 = `(工厂全工序产期 + 头程上架天数) × 旺季放大系数(1.3–1.5)`（`FBA可售DoS ≥ 30天` 且 `含在途总DoS ≥ 40–45天`）。
   - **长尾利润款 / 稳定现金牛**：考核净利率与自然位稳定度；预算花不完（利用率 `<70%`）属正常搜索容量上限，**严禁机械催加预算**。
   - **节日/季节脉冲款 & 衰退老品 / 清库存**：淡季/老品低销量期防退货分母失真；`清库存`（`7d ad spend = 0` & clearance pricing）彻底屏蔽「加预算 / 45天熔断 / 改模具」卡片，专走砍冗余变体与 Coupon/价格阶梯回笼现金。

1. **废除无解释黑话“三门全绿” & 主推子 ASIN 动态锁定**：
   - **Transparent 3-Gate Mandate (禁止黑话“三门全绿”)**: NEVER output an unexplained shorthand label like `"三门全绿"`! Every diagnostic summary, Excel overview, or Feishu card reporting gate status MUST explicitly show **each gate's measured value + exact threshold** (e.g., `利润门🟢(净利率16.1%≥10%, CPA $4.84≤0.85×毛利$7.35)｜库存门🟢(可售38d≥21d)｜口碑退货门🟢(4.2★≥4.2★, 30d退4.0%≤黄线4.8%)`).
   - **Dynamic Hero Child Lock**: Cross-join `get_product_analyze_list(dim_type=1)` (mature 7d/14d units & ad spend) with `get_sp_ad_product_list(state="enabled")` to dynamically lock the true active Hero Child ASIN(s) ranked by **ad spend share + order share (Top 1–3)**; never copy static hero SKUs from legacy sheets.

2. **分层库存天数硬门控（已断货关停 vs 临断禁扩控流）+ 在投零库存子体三分支处置**：
   - **3/7/14/30 加权流速防失真**: Compute weighted daily velocity (`0.35×7d + 0.30×14d + 0.20×30d + 0.15×3d`). If a hero SKU hits `FBA可售 = 0` or 7d sales drop `> 40%` due to stockout, **backtrack to pre-stockout 14d/30d normal daily velocity**. Always separate **`FBA可售DoS`** (can we sell/scale right now?) from **`含在途总DoS`** (will inbound bridge the gap?).
   - **库存三级硬动作（严禁把远期在途当现成可售去扩量，严禁 0 库存还写降 Bid）**:
     - **① 已断货 (`FBA可售 = 0`)**：立即 **暂停/关闭对应断货子体或单品广告**！**严禁输出“小幅降 Bid 稳住不断货”**（已经 0 库存无法靠降 Bid 稳住）。
     - **② 临断控流区（成熟款 `1 ≤ FBA可售DoS < 15天`；新品冷启动 `1 ≤ FBA可售DoS < 14天`）**：**一票否决任何扩量 / 加预算 / 提 Bid 建议**！优先输出 **「控流防断货（小幅下调大词/自动 Bid 或锁定日预算上限）+ 核查在途签收节点/紧急催补货」**（仅当快递在途已处于 `接收中/5天内必上架` 且总 DoS 充足时可维持原速观察）。
     - **③ 安全扩量绿线**：常规款必须满足 **`FBA可售DoS ≥ 21天`**（且 `含在途总DoS ≥ 35天`；旺季爆款 `可售DoS ≥ 30天` 且 `含在途 ≥ 40–45天`），才允许输出提预算/扩量动作卡（`15 ≤ 可售DoS < 21天` 为黄灯稳流观察区，维持不扩）。
   - **在投零库存子体雷达（区分断货前历史花费 + 处置三分支）**:
     - **Pre-Stockout Spend Check**: Cross-check `T-1 / T-2` (post-stockout days) spend/clicks on the `FBA可售 = 0` child ASIN! If the 7d spend (e.g., `$37` for 7 orders) occurred *before* stockout at healthy ACOS and post-stockout spend is already `$0`, state clearly `"7d花费系断货前正常出单产生，仅核实广告组内该零库存子体已暂停防复烧"`, NOT `"断货仍在空烧"`.
     - **Three-Branch Handover Logic (严禁一律机械写“交接给有货子体”)**:
       1. **同组已含主力/其他在售子体**（如自动/多变体同组）→ **仅在该广告组暂停零库存子体，无需交接**；
       2. **该断货子体专属词根/特定颜色尺寸活动**（其余变体属性不匹配）→ **直接暂停该广告活动，待到货重开**（严禁塞入不匹配变体）；
       3. **通用词单子体活动且组内无其他在售子体** → **暂停零库存子体，并将通用词承接至同父体 `FBA可售DoS ≥ 21天` 的主力子体**。

3. **全 4 版位（TOS / ROS / PP / Off-Amazon）最差效率版位靶向止血 + 悬殊样本保护锁**：
   - Always pull **clicks, orders, CTR, CVR, and CPA/ACOS** across **TOS (顶部)**, **ROS (其余搜索)**, **PP (商品页)**, and **Off-Amazon (站外)**, plus SB (`get_sb_campaign_list` & `get_sb_hour_placement_report`).
   - **Target Worst-Efficiency Placement, NOT Highest-Spend Placement (严禁盲砍第一大花费版位)**: When a campaign's blended `CPA > 广告前毛利`, compare CPA across all 4 placements and target the **bleeding placement with `clicks ≥ 15` (or spend share `≥ 15%`) AND the highest CPA / worst over-GP ratio** (e.g., if `PP` CPA is `$8.94` while `ROS` has 47 clicks / 1 order / CPA `$23.27`, target `ROS`, NOT `PP`!).
     - If the bleeding placement is **TOS or PP** → lower its placement Bid+ modifier.
     - If the bleeding placement is **ROS or Off-Amazon** (no negative modifier in Amazon Ads) → **lower campaign Base Bid by `15%–20%` AND add `+20%–30%` placement modifier to profitable/efficient TOS or PP** so ROS/Off-Amazon shrinks without starving winning placements.
   - **Sample & Volume-Disparity Lock**: Boosting a placement requires **`clicks ≥ 40 AND orders ≥ 5`** with 7d/14d directional consistency; if a secondary placement has `< 15%` of the primary placement's clicks, never crown it "superior" or cut the primary placement based on it.

4. **广告活动角色分层（主攻 vs 捡漏）+ 精确点名具体活动与预算消耗率分流**：
   - Classify campaigns by role: **SP 精准**、**SP 广泛**、**SP 高价自动**（严否词）、**SP 低价捡漏自动**（宽容留低 CPC 长尾，禁套用大词严苛否词线）、**SB 品牌广告**。
   - **Mandatory Exact Campaign Citation**: Every ad optimization, bleed-control, or low-margin card MUST name **exact Campaign Name (& ID), role, daily budget, 7d spend, utilization %, CPA/ACOS, and offending search terms/placements**. Never emit generic advice without naming specific campaigns.
   - **Budget Utilization & Inventory Triple-Check for Scaling**: Recommend `"+20% 日预算"` ONLY when **`预算利用率 ≥ 80%` AND `活动 CPA ≤ 广告前毛利` AND `FBA可售DoS ≥ 21天`**; if **`利用率 < 70%`** (预算花不完), forbid raising budget and route to raising core keyword Bid / winning placement Bid+ / exact long-tail expansion.

5. **退货率陡升三重防误报门控 + 自动拉取汇总买家 1–3★ 差评**：
   - **Three-Condition AND Gate for Return Spike (彻底消除低基数与主推断货缩量误报)**: Trigger **「退货陡升查 VOC」** ONLY when ALL THREE conditions hold simultaneously:
     1. **绝对水位过线**: Short-term (7d/14d) return rate **`> 该二级类目健康中位数 P50` AND `≥ 5.0%`** (any fluctuation still `≤ P50` or `< 5.0%`, e.g., `1.8% → 2.8%`, is healthy noise—NEVER alert, and NEVER label a rate `< P80` as `"超P80红线"`!);
     2. **销量分母充足防断货失真**: Current window shipped units **`≥ 50 件`** (if hero stockout or tail shrinkage drops 7d sales `< 50` units—e.g., 24 sales with 6 lagged returns = `25%`—automatically evaluate on **14d or 30d sales denominator `≥ 50`** instead of alerting on a shrunken 7d denominator);
     3. **绝对退货增量显著**: Current window return units **`≥ 8 件` AND absolute increase vs 30d baseline `≥ +3.0pp`** (abolish standalone `≥ +30%` relative-change triggers!).
   - **Mandatory Auto-Review Summary**: Whenever 30d return rate breaches dynamic red line `MAX(P80, P50 + 3.0pp)`, passes the 3-condition return-spike gate, or rating `< 4.2★`, automatically call SellerSprite `asin_review_list` (`star: [1, 2, 3]`, `sortField: "DATE"`, `size: 50`) to output **Top 3 差评痛点、占比与问题子体** (认知差 vs 实物品控硬伤).

6. **双轨利润闸门 + 低净利（`0%–10%`）三分支精准根因路由**：
   - Gate 1 checks BOTH **Ad Unit Economics (`CPA` vs `模拟广告前毛利 GP`)** AND **Parent Shipped Full-Chain Net Profit / Margin**. Mature parent 7d/30d net profit `< $0` → **`🔴 P0-整体亏损止血`**; net margin `0%–10%` → **`🟡 P1-低利改善预警`**.
   - **Three-Branch Low-Margin (`0%–10%`) Routing (严禁无脑刷“收口泛流量聚焦主推”)**:
     - **分支 ① 广告超毛利失血 (`CPA > 广告前毛利` 或存在明显亏损活动)** → **点名具体超毛利高耗费广告活动名称**，执行最差版位压降 / 降 Bid / 否高点击 0 单词；
     - **分支 ② 跨变体预算错配 (`直接归因纯度 < 50%` 且核实预算确花在低转化慢动子体)** → **点名具体混投活动与慢动子体 ASIN**，暂停慢动子体把预算切回主推；
     - **分支 ③ 广告本身盈利达标 (`CPA ≤ 广告前毛利` 且预算已集中在主推子体，如 `B0H1R3ML7W`)** → **严禁误砍合格广告！** 明确指出低利根因为 **`自然单占比偏低（<40% 致总 TACOS 高）` 或 `放量期 CTR/CVR 滑坡` 或 `Coupon/退货损耗/头程成本挤压`**，动作直接指向 **测试新主图提 CTR、拆查自然 vs 广告 CVR 优化详情页、或校准价格与 Coupon 力度**。

7. **任务标签联动前置降噪**：
   - Enforce Rule 0 mission tags upfront so `清库存` / `衰退老品` / `新品冷启动` / `节日脉冲` / `稳定现金牛` never receive contradictory mechanical scaling, false stockout-denominator return spikes, or off-mission alarms.

8. **经营复利与产品线进化层（纠正“只止血不进化”偏差）**：
   - **Natural CVR vs Ad CVR Split**: Always split **自然转化率** vs **广告转化率** (plus MoM trend) to distinguish ad-traffic mismatch from listing conversion drop (e.g., scaling dilution requiring main-image testing).
   - **Weekly/Monthly Evolution 4-Point Check**: ① Retire slow redundant variants; ② Turn recurring physical VOC limits (e.g., single-bar-size spring lock, half-eternity spinning) into next-gen redesign briefs for `dingfeng-dev-radar`; ③ Monthly reverse-ASIN keyword gap mining across Top 10+ competitors; ④ Creator Connections unboxing/fit-demo video seeding.

9. **v3.3 多卡并行架构与全量 11 类行动卡库（Batch 1 + 2 + 3 全链路打通 · 2026-12-15 固化）**：
   - **Multi-Card Parallel Evaluation**: Never use a single mutually-exclusive `if/elif` chain that swallows secondary opportunities when a listing hits stockout/loss. Run all 11 card families independently so one parent ASIN can emit multiple distinct single-variable action cards (each card = 1 row in Feishu with a dedicated `卡片类型` column and 4 mandatory fields: `触发证据(数值+阈值)` / `精确对象` / `单一动作` / `7/14天验证目标`).
   - **Balanced Quota Control (防信息过载 & 防单类刷屏)**: Sort all cards by `P0 > P1 > P2` and estimated weekly dollar impact. Cap the daily main push queue at **Max 3 cards per Parent ASIN**, **Max 20 cards per Operator**, and **Max 4 cards per Card Family per Operator** (reserving balanced operational slots per operator for `广告否词 / 机会词加投 / 价格促销 / 达标扩量`); overflow cards enter the `待办池` view automatically without being dropped.
   - **Batch-1 Active Card Families (赛狐现成接口全自动触发)**:
     1. **库存预警扩展**：① **补货下单提醒**（非清仓品 `加权日销 ≥ 1.0/天` 且 `含在途总DoS < 交期+15天安全垫` [常规50d/爆款60d] → 输出建议补货下单量）；② **冗余库存与长仓费预警**（`可售DoS > 120d` 且 `可售 ≥ 80件`，或 `库龄>180天 ≥ 20件`，或近 60d 长仓费 `≥ $5` → 清货/移除）；③ **FBA 货件卡收货预警**（`DELIVERED/CHECKED_IN/RECEIVING` 货件超 7 天无更新，且 **`未收件数 ≥ 10 件` 且（`未收占比 ≥ 3%` 或 `≥ 30 件`）** → 过滤零星 1–9 件尾差噪音，索取 POD 开 Case 索赔）。
     2. **促销与 BD/LD 策略**：① **促销异常修复 / 7 天内到期续期**（Coupon / 秒杀 BD·LD / 会员折扣状态为 `SUPPRESSED/NEEDS_ATTENTION` 或 7 天内到期 → 修复/按折后净利率 `≥10%` 续期，泛欧多站同款券合并出卡防刷屏）；② **BD/LD 提报机会**（无在跑秒杀、`可售DoS ≥ 60d` 且 `可售 ≥ 150件`、`净利率 ≥ 12%`、`星级 ≥ 4.2★` 且折后净利率仍 `≥ 10%`）。
     3. **评论变动预警**：近 7 天新增 1–3★ 差评 `≥ 2 条`（新品 `≥ 1 条` 1–2★），或周环比星级下降 `≥ 0.1★`、评论数骤减/监控到被删评论（`reviewStatus=2`）→ 汇总原文痛点区分认知差 vs 品控硬伤。
     4. **配送费变动 → 申请重测（严守同口径对比防欧洲低价 FBA 误报）**：① `amz_profit_fields(dimension="asin", profit_caliber_type="shipment")` 近 7d **实扣**单件 FBA 配送费 vs 上月**实扣**基线（两期销量均 `≥ 5 件`），**同时满足上涨 `≥ 0.25`（当地币种）AND `≥ +8%`**；② 同父体**同件数/同规格**在售兄弟子体前台 `fbaFees` 较中位数跳档 **`≥ +0.45` 且 `≥ +15%`**（自动剔除多件装/套组差异，严禁拿前台标准预估价去比欧洲站低价 FBA 实扣价）→ 核实尺寸开 Case 申请 Cubiscan 重测与索赔。
     5. **Listing 异常预警**：扫描 `get_online_product_page_list` 在售库存子体（`可售 ≥ 3 件`）：① **`onlineStatus != Active`**（变狗/禁售/不完整）→ P0 排查申诉；② **`buyBoxWinner == False`**（丢购物车/跟卖或价格抑制）→ P0/P1 赶跟卖或调价恢复；③ `get_product_change_record_list` 异常/同步失败日志。
   - **Batch-2 Active Card Families (赛狐 `create_ad_download_task(report_type_code="adSearchTermReport")` 14天客户搜索词全量导出)**:
     6. **广告否词·双轨否词（精准否词 + 词根转化率词组否定 Negative Phrase）**：剔除 `精确匹配`（精确词改降 Bid）及已否词表，并隔离多品混投 Bulk 活动防错配——① **精准否定 / 否 ASIN**：常规广泛/词组/高价自动 **`点击 ≥ 12 且 0 单` 或 `花费 ≥ 1.5×毛利 且点击 ≥ 8`**（低价捡漏自动放宽至 **`点击 ≥ 25` 或 `花费 ≥ 2.0×毛利`**），自动区分 `Negative Exact` 与 `否定商品(ASIN)`；② **词根转化率统计 → 词组否定 (`Negative Phrase`)**：按活动聚合非精确搜索词 1-gram 词根（跨 `≥ 2` 个不同搜索词），当 **`词根点击 ≥ 15 且 0 单`（花费 `≥ 1.2×毛利`）** 或 **`词根点击 ≥ 25 且词根 CVR < 3.5%`（低于活动均值 45% 且 `CPA > 1.5×毛利`）** 时推荐词组否定；**强制核心词根防误杀锁**：自动剔除所有通用类目词、本品标题词及任何高转化盈利词（`≥2单 & CPA≤毛利 & CVR≥8%`）所含词根，严禁误杀主力流量！
     7. **机会词加投·高转化词收割**：前置校验库存门（`FBA可售DoS ≥ 15天`，新品 `≥ 14天`），从广泛/词组/自动词中挖出 **尚未建精准投放**（同时核对 `get_sp_keyword_list` 与报告内 `精确匹配` 行去重）且满足 **`本品订单 ≥ 2 单`（本品归因占比 `≥ 50%`）、`CPA ≤ 0.85×毛利`、`CVR ≥ 10%`** 的高转化词，给出建议初始 Bid（`CPC × 1.05`）新建/加入【SP精准】。
   - **Batch-3 Active Card Families (卖家精灵 `ss_mcp` Streamable HTTP · Windows Schannel 严格 TLS · 额度按周缓存复用)**:
     8. **核心词自然位下降预警**：调用 `keyword_asin_list` 对比当前滚动近 30 天（`LAST_30_DAYS`）与上月归档（`MONTH`）Top 8 高流量份额核心词（月搜 `≥ 800`、原自然位 `≤ 50`）：**掉出首页（`≤48 → >48` 或跌出榜单）或自然位下降 `≥ 5 位`** 即预警，自动关联同期库存断码/降星/低自然占比诱因，路由至【SP精准】TOS 卡位与标题/主图核查。
     9. **价格策略·竞品锚定调价（严禁按自身净利率 ≥15% 单独提价）**：调用 `asin_detail` + `asin_related_list` 严格同形态同材质过滤直接竞品（支持英/德/法/西/意多语件数折算 `Paare/Pairs/Lot de/Set of`），计算竞品单件价中位数与竞争红线（强竞争 **`0.60×`** / 常规竞争 **`0.80×`**）：① **降价/加券**：我方到手单件价 `> 红线 × 1.05` 且 `CVR < 类目 P50 × 0.88`，按安全折扣上限 `(当前净利率 - 10%) / 0.85` 给出 **守住折后净利 ≥10%** 的优惠券方案（若连 5% 券都会破 10% 底线则严禁裸降，改走主图/件数重构）；② **提价空间**：我方到手单件价 **`≤ 红线 × 0.85`** 且 `CVR ≥ 类目 P50`、`可售 ≥ 30天`、`评分 ≥ 4.2★` → 建议 `+3%–5%` 小步测提（提价后单件价仍须 `≤ 红线`）。

10. **v3.4 卖家精灵流量趋势前置判定、规则门禁去噪与主管验收闭环（2026-12-28 固化）**：
    - **SellerSprite 流量趋势与季节性前置雷达 (`ss_traffic_trend.py`)**：通过 `ss_mcp` 周期缓存 13 大品类 36 个月亚马逊月度搜量（`keyword_trend`，30天刷新）+ 周度 Google 热度（`keyword_google_trend`，周一刷新，周二至周日 0 消耗），自动识别强季节品（峰谷比 `≥1.55×`）、淡季低谷（月指数 `≤0.80×`）及大促/节后回落窗（如圣诞节后 `12-24~01-05`、情人节后、母亲节后、Prime Day/BFCM）。
      - 淡季/节后回落期：**禁止激进 `达标扩量`**，**禁止 `BD/LD` 盲报**，**禁止冗余/价格策略直接上 `20%` 大额裸券**（先稳价控广或 5%–10% 小步测弹，防白损净利）。
    - **v3.4 精准规则门禁去噪**：
      - **机会词加投**：在 `FBA可售DoS ≥ 15d` 基础上追加硬门槛 **`评分 ≥ 4.2★` 且 `7d CVR ≥ 5%` 且 `父体净利 ≥ 10%`**（低分/低转化链接先修页面与质量，严禁扩词放大亏损）。
      - **核心词自然位预警**：自动过滤竞品品牌词（如 `lolias/pavoi/fine4u/...`）与超大泛词（如 `earrings for women / women's earrings / stud earrings` 及抓球器类 `piercing kit / nose ring`），且 **`FBA可售DoS < 15d` 禁推自然位加价卡**。
      - **配送费重测双护栏**：美国站父/子体 `DoS < 28d` 跳过实扣跳涨（排除**低库存水平费**），且交叉校验赛狐目录标准 `fbaFees` 未跳档时跳过附加费波动。
      - **Listing 有货不可售**：可用库存门槛提至 **`≥ 5 件`**（剔除 1–2 件瑕疵残次误报）。
      - **复产冷启豁免**：断货刚补回 `≤ 5 天` 的链接暂降级为 `🟡 P1 复产冷启观察`，不按成熟款发 `🔴 P0 整体亏损止血`。
    - **3 天反馈静默期 + 主管验收红榜 + 分轨效果验真与沉淀库**：
      - **3 天静默**：锚定运营真实 `反馈日期`（锁入不可变台账，系统回写验真绝不重置时钟），按 `(店铺, 父ASIN, 细分场景)` 在 Top-20 配额分配**之前**前置静默 3 天。
      - **反敷衍校验 + 主管验收焦点**：`已执行/微调执行` 反馈 `< 4` 个有效字自动打标 `⚠️ 敷衍待补动作`，与 `🔴 未处理P0`、`🔴 T+7恶化需复盘` 三合一汇总到 `🚨 主管验收红榜`。
      - **分轨验真 + 季节校准**：运营备注「暂不调整/旺季已过/观望」归为 `⚪ 策略观望(非失效)`；`广告否词` 行为优先（先看是否退出高耗榜与 CPA）；节后/淡季结合卖家精灵流量趋势与同店中位环比做相对校准防误杀；`评论变动/退货VOC` 改走 **T+14 / T+30 长周期质量观察**（仅急性崩盘如降星 `≥0.2★` 或 7d 利润暴跌 `≥$200 & 销量-40%` 立即告警）。
      - **沉淀库去虚胖 + 反面避坑库**：在 `🏆 灵犀有效改善动作沉淀库` 中打标 `归因纯净度`（`🎯 单动作纯归因` vs `🔀 同ASIN多动作并发(共因)` 防重复累加利润），并同步沉淀 `⛔ 反面避坑教训` 供周会复盘。

11. **v3.5 数据真值闭环、全量精准去重与单品规格档案本体（2026-12-29 固化 · 融合孙子琴+林倩芬第三轮实盘反馈）**：
    - **实盘 7 天 4 版位强制刷新（废除历史静态缓存）**：`Batch 1` 每日并行通过 `create_ad_download_task(report_type_code="adSpaceReport", time_unit="summary", state_list=["enabled"])` 拉取成熟 7 天实时 4 版位（`TOS / ROS / PP / Off-Amazon`），并仅保留 `已开启` 的单品聚焦活动（`≤2` 父体），彻底消除已整改活动（如站外已切限流后的 `E0032`）凭历史缓存反复推卡。
    - **目标活动级全量分页去重 + 30 天出单词保护（修复美站截断与 `cp_neg=0` 漏洞）**：
      - **精准词去重**：对候选机会词对应父体的所有在投活动按 `campaign_id` 逐一调用 `get_sp_keyword_list`（精简 `options.fields` + `page_size=200` 全分页），彻底消除全店拉取触发 `RESULT_BUDGET_EXCEEDED` 导致美站在投精准词（如 `baoding balls`）被重复推荐。
      - **已否词全量核对**：对候选失血活动按 `campaign_id` 全分页拉取 `get_sp_negative_keyword_list`（废除 7,500 条截断）与 `get_sp_campaign_ne_keyword_page(page_size=100)`（严守 schema 上限 100），同时校验 **`Negative Exact` 精准匹配 + `Negative Phrase` 词边界包含**。
      - **30 天出单词防误否锁**：同步导出近 30 天客户搜索词报告，凡近 30 天出单 `≥ 2 单` 且 `CPA ≤ 1.15×毛利`（或 `≥3单 & ≤1.35×毛利`）的词自动锁定保护，严禁因 14 天偶发 0 单误否潜力词。
    - **全口径 FBA 现货含库间转运库存**：`Batch 1` 从 `get_online_product_page_list(inventoryManage)` 聚合 `fc_transfer = reservedTransfer + reservedProcessing`，拆分 **`可售 DoS`**、**`现货含转运 DoS`** 与 **`含转运在途总 DoS`**；当库间转运已覆盖 `≥ 15 天` 时，`临断禁扩控流` 自动降级为 `🟡 P1 稳速等转运释放`，`补货下单提醒` 扣除库间转运量防多采误判。
    - **单品规格与核心词档案本体（`product_profile_sync.py` ↔ 飞书 `🧬 灵犀单品规格与核心词档案`）**：
      - 每日在 Batch 1 后、Batch 2/3 前自动解析各父体在售子体 `variationChildStr` 与标题，提取在售色系/材质、主推物理规格（`carat_ctw` / `size_mm` / `gauge_g` / `length_in` / `pack_count`）及高置信度自动排除属性（如无玫瑰金变体自动排除 `rose gold/rosegold`、无铃声保定球自动排除 `chime/bell`）。
      - 双向同步至飞书 `🧬 灵犀单品规格与核心词档案`（**严禁覆盖**运营人工维护的 `人工确认·核心词`、`人工补充·排除属性`、`人工锚定·同尺寸主竞品ASIN`、`核心词保护` 4 列）。
      - `Batch 2` 机会词剔除所有命中 `excluded_attrs` 的词；`Batch 3` 自然位优先追踪人工核心词、剔除无售属性词并收紧 Top-15 退出告警（仅 `prev_rk ≤ 20 & 月搜 ≥ 5,000` 标为 `退出Top15流量词(请核对日级排名)`，禁用误导性“跌出榜单”）；竞品调价强制对齐 **同克拉（`±30%`）/同尺寸（`±25%`）/同链长（`±20%`）**（人工锚定竞品优先）。
    - **飞书个人视图必显 `推卡日期`**：所有日常待办与否词视图默认展示 `推卡日期`，确保运营按日期清晰复盘与交接。
    - **v3.5.1 英欧（UK ↔ EU）物理真库存拆解与 EFN 假镜像防坑铁律（2026-12-30 固化）**：
      - **根因**：英国与欧盟库存物理隔离，但开通 UK↔EU 远程配送（EFN）后，欧盟本地断货（`0` 件）时亚马逊后台与赛狐普通库存栏会把英国仓可售数镜像显示到 DE/FR/ES/IT，引发丢购物车（EFN 跨境加价）+ 配送费暴涨至 `€4.96`（非尺寸量错）+ 库存虚胖。
      - **系统三信号秒判法**：亚马逊库龄（`invAge0to90~365+`）严格按物理运营中心生成、绝不镜像 EFN；当欧盟子体满足 **`EU available > 0` 且 `EU 库龄合计 ≤ 不可售(unfulfillable)`**，且 **`EU 可售 ≈ UK(57140) 可售` 或 `EU fbaFees ≥ €4.20`** 时，100% 确诊为 **UK→EU EFN 假库存**。
      - **四重联动防误报**：① 自动扣除欧盟侧假镜像数量（真实欧盟可售归 `0`）；② 专卡输出 **`库存预警·英欧EFN假库存(欧盟断货)`**（路由至直发欧盟仓补货或关闭对应 SKU 的 EFN）；③ `Listing异常·丢失购物车` 跳过 EFN 镜像子体，严禁误按跟卖排查；④ `配送费变动·申请重测` 自动跳过 EFN 镜像与 `€4.20+` 跨海档，严禁误开 Case 申请 Cubiscan 重测。
    - **v3.5.2 核心词自然位衰退四维智能归因（2026-12-30 固化）**：
      - 凡触发 `核心词自然位·排名下降预警`，`Batch 3` 自动对该下滑主核心词按周缓存拉取卖家精灵 `ss_mcp` 三维外部情报（周一刷新、周二至周日 0 消耗）：① **`asin_list(bestSellingVariant=True)`** 抓取该词 Top 12 头部竞品的当前到手价/历史均价/Coupon 降价动作，以及近 6–9 个月上架的 **强力新品黑马**（按上架时间 + 月销 + 月增速 + `NewRelease` 标识别）；② **`keyword_trend`** + **`keyword_batch_info`** 抓取该核心词自身月搜环比/同比变化、Exact CPC 与购买率；③ 交叉叠加我方 Batch 1 内部诊断（库存/EFN 假镜像/评分/退货/CVR）。
      - 直接输出 **`【衰退主因】`** 并按主因精准分流动作：**内因滑坡先止血禁盲加 TOS**、**竞品低价/降价压制先核价与测券/差异化主图**、**强力新品抢坑点名拆解黑马并考虑定投反击**、**大词盘面收缩稳价控广禁抢缩量流量**、仅在**盘面平稳/走高且无强新品低价硬伤**的纯权重掉队场景下才精准加码 TOS 溢价。
    - **v3.6 机会词加投四轨收割体系（统一前置 4 门禁：`DoS≥15d/14d`、`≥4.2★`、`CVR≥5%`、`净利≥10%` + 单品属性排除 + 实时精准词全去重 · 2026-12-30 固化）**：
      - **轨 ① `机会词加投·竞品高自然位反查`（Batch 3）**：仅在同形态同材质同规格竞品中筛选**我方具备明确优势/差异化**（单件价低 `≥15%` / 评分高 `≥+0.2★` 且 `≥4.3★` / 多件装单价优势）的 Top 2 竞品，按周缓存反查 `keyword_asin_list`（周二至周日 `0` 消耗），挖掘竞品自然位 `≤24`（首页前半页）、月搜 `≥1,000`（EU `≥400`）、我方无位或落后且未建精准的蓝海词。
      - **轨 ② `机会词加投·高转化词收割`（Batch 2）**：14 天广泛/词组/自动搜索词中跑出 `本品≥2单 & 归因≥50% & CVR≥10% & CPA≤0.85×毛利` 且未在实时精准词库的出单好词。
      - **轨 ③ `机会词加投·自身自然词补投`（Batch 3 · 0 额外消耗）**：反查自身已有首页自然位（`rank ≤ 48`、月搜 `≥1,000`）但无广告位、未建精准且近 14d 广告曝光 `<50` 的高相关词，补足付费曝光冲刺 Top 10。
      - **轨 ④ `机会词加投·低曝光高转化放量`（Batch 2 · 0 额外消耗）**：挖掘已投精准词中 `点击≥3 & 本品≥2单 & CVR≥12% & CPA≤0.75×毛利` 但近 14d 曝光 `<450` 次的好词，自动分流 **4A 大词侵占预算**（同活动大词占 `≥50%` 花费 → 拆出独立小词精准活动）与 **4B 出价偏低曝光不足**（小步提 Bid `+15%–20%` 或补 `+15%` TOS 溢价）。
    - **v3.6.1 动态新品全量纳管与飞书归属认领闭环（2026-12-30 固化）**：
      - **打破静态 56 款 CSV 盲区**：Batch 1 每日自动扫描灵犀 8 店全部活跃父体（近 7 天销量 `≥3` OR 近 7 天广告花费 `≥10` OR 近 30 天销量 `≥10`），自动拉取在线目录、EFN 镜像检测、FBA 实扣配送费并全量汇入 Batch 1 / Batch 2 / `🧬 灵犀单品规格与核心词档案`；Batch 3 同步启用配额保护的增量拉取（优先为新品冷启动与高销动态品补齐卖家精灵缓存，非周一上限 12 款/日）。
      - **四级责任归属 + 飞书双向认领**：优先读取飞书 `🧬 灵犀单品规格与核心词档案` 的人工列 **`人工确认·责任运营`**（含 `非灵犀/不纳管` 剔除项，填写后实时生效且绝不被系统覆盖）→ `OWNER_OVERRIDES` → 欧洲站默认 `肖雨(21EU)` / 赛狐 `devList`；对美区 `devList` 为空的归属不确定新品，自动标记 **`待认领(归属待确认)`**，同步推送 **`档案维护·新品归属待认领`** 行动卡并在飞书档案表/早报提供 **`❓ 待确认责任运营(请填写)`** 一键视图供主管或运营勾选认领。
    - **v3.7 运营实战精准度清零 + T+7 恶化自动回流闭环 + 主管每日决策简报（2026-12-30 固化）**：
      - **十大实盘误报根因清零**：① 趋势雷达严禁未匹配品类兜底 `moissanite earrings`（非饰品返回未匹配中性）；② 断货关停/零库存停投强制双重实证（SP 广告商品启用态 + 近 2 日真实花费 `≥1.0`），彻底杜绝“广告早已关闭仍反复推送”，且在投活动引用按 7d 实耗排序防引已停词空活动；③ Batch 2 全状态拉取 `enabled + paused` 关键词，机会词自动剔除**历史曾投过但被关闭的词**，否词自动剔除**已暂停投放词的历史点击**及**同父跨活动已盈利出单词**；④ Batch 3 排名下降强约束产品主题重合度、排除明星/泛词、同规格同件数竞品过滤、明确标示“近 30d 月均自然位”并在 Top-20 销量平稳时消噪，且在跑 Coupon 自动去重不重复推加券；⑤ 飞书单品档案新增 **`人工标注·产品阶段(清库存打标)`** 并实时联动 v3.3 反馈台账，且成熟品净利 `<-15%` 严禁推补货；⑥ 欧盟 EFN 假库存全卡片显式标注“欧盟本地物理可售=0（后台显示系 UK 仓镜像）”。
      - **当日已完成配额扣减 + 分级静默 + 即时可见视图**：同日重跑自动扣除该运营当日已完成件数（严禁同日重复满额再推 20 张），新增 **`✅ 今日已完成反馈`** 动态视图让填完的记录立即可见；静默期升级为分级制（清库存 30 天 / VOC·评论·配送费 14 天 / 价格·促销·冗余·补货·自然位·复盘 7 天 / 断货已关 5 天 / 常规 PPC 3 天）。
      - **T+7 恶化自动回流运营闭环**：验真先剔除清库存与 T+3 噪点，仅对真正 T+7 恶化项自动生成 **`复盘整改·T+7效果恶化复盘`** 卡派回负责运营的 `今日待办`（每人每日上限 2 张），要求 48h 内按 3 项标准（归因/撤回或加码/下一步动作）提交复盘；**仅当超 48h 未复盘或二次恶化时才升级至主管简报**。
      - **主管每日决策简报 + 每日 3 条实盘灵感提案（替代翻看复杂验收红榜 · v3.7.1）**：`generate_manager_daily_brief.py` 每日自动汇总前一日/当日经营实盘与运营反馈，通过飞书专属机器人 `manager_webhook_url` 私发 1 屏 **60 秒极简决策简报**（① 团队执行率 / ② 待主管拍板事项 ≤5 条 / ③ T+7 回流与驳回信号 / ④ **每日 3 个数据驱动的高价值中台优化灵感**，从 7 大经营与反馈信号维度按周影响额与新鲜度衰减自动遴选，杜绝空话与重复）。
    - **v4.1 单品 360° 专业运营工作台 + 易数父子件 BOM 供应链联动 + 中台直填闭环（2026-12-31 全面落地）**：
      - **操作主入口升级（中台直填 + 飞书提醒与监督）**：运营直接在局域网 Web 工作台（`http://192.168.10.216:8765`）按单品看全盘并直接填写行动卡执行动作（状态 + 动作标签 + `调前→调后` + 备注）、记录非卡片主动调整、在线完善单品档案（`人工确认·责任运营 / 产品阶段清仓打标 / 核心词 / 排除词 / 锚定竞品 / 30天禁否词`）；所有提交由 `workbench/wb_actions.py` 写入不可变本地审计日志 `lingxi_v40_action_audit_log.jsonl`（自动拍 T+0 指标快照供 T+3/T+7 回测）、立即更新静默表并**实时双向回写飞书台账与单品档案表**；飞书群早报与主管简报保留作为每日提醒与监督入口。
      - **独立模块：易数中台父子件 BOM 库存 & 采购催货联动（`pull_lingxi_yishu_inventory.py`）**：严格按店物理隔离至灵犀 4 大国内专属仓（`48-US→a-us-xy`、`28-US→a-us-qj`、`29-US→a-us-mj`、`21-EU→a-eu-lj`，杜绝跨子公司与 `XDC` 重复累加），串联 `list_inventory` + `list_assembly_materials`（BOM 父子件配比与损耗）+ `list_outsourcing_orders`（在跑加工单）+ `list_procurement_progress`（已签收待质检上架）+ `order.list_orders`（在途 PO 与精确采购员姓名）+ `list_products`；在单品 360° 独立 Tab **「🏭 中台父子件 & 催货」** 自动算出木桶可组装套数、标红瓶颈子件、给出 7 态智能动作（`🟣 子件齐套·可提交组装` / `🟠 瓶颈子件缺货·找采购【XXX】催货` / `🟡 待质检上架` / `🔴 无货无采需下采` / `🔧 组装加工中` / `🔵 备货锁定` / `🟢 现货充足`）并支持一键复制催货/组装话术。
      - **临断货控速铁律 v4.1（先收券 + 竞争度门禁）**：高净利临断款先判定是否挂有大额在跑 Coupon（优先收紧或暂停 Coupon 而非硬涨原价）；仅当同规格强竞品少且净利 ≥20% 时才允许小步提价 `+5%~8%` 控速保利，强竞争赛道坚决保自然位、严禁盲目涨价或降价打乱权重。
    - **v4.2 按运营个人待办队列 + 全局 7/14/30 天多周期对照（2026-12-31 落地）**：
      - 顶部新增独立 **「🔥 待办行动卡」** 视图，支持一键按责任运营切换查看每个人单独的未处理行动卡（含队列/优先级/类型筛选、直接在卡片上提交执行与飞书双向同步，且左侧目录快筛徽标随运营实时重算）。
      - `pull_lingxi_multiwindow_metrics.py` 与 `Batch 1` 每日自动输出 `7d / 14d / 30d` 三窗口实盘指标，工作台顶栏新增全局 **`近 7 天 | 近 14 天 | 近 30 天`** 切换器，覆盖全盘总览、154 款表、左侧栏与单品 360°（含 7d vs 14d vs 30d 横向趋势对照条）。
    - **v4.3 AI + 卖家精灵 MCP + Ecomtool 五步关键词与词根词库工作台（2026-12-31 落地 · 融合 Ecomtool V3 + 林倩芬 + 孙子琴实盘方法论）**：
      - 独立引擎 `workbench/kw_library.py` + 前端 5 步工作台 `workbench/static/kwlib.js`（同时挂在顶部 **「📚 词库搭建」** 支持在售 154 款及未上架新品，并嵌入每款单品 360° 第 6 Tab **「📚 词库 & 词根」**）。
      - **Step 1 竞品抓取与人工确认**：融合人工 3–5 个种子竞品 + 核心属性词 + `asin_related_list` + `asin_list(bsr<=100,000, bestSellingVariant=True)` + 近 6 月高增长新品（`availableMonth=6`），AI 评分自动分入 `强势同款 / 高潜新品 / 弱势同款`，支持手工补录 ASIN，**必须人工勾选确认竞品池后再反查词库**。
      - **Step 2 多竞品全量反查 & Ecomtool 四黄词分层**：一次批量 `keyword_asin_list`（最多 20 ASIN × 3–4 页 = 300–400 词，彻底解决单品 MCP 词太少痛点），严格按 Ecomtool `选词分析` 规则计算 **Top 3 / Top 8 / Top 16 / 首页(Top 48) 四黄标记 + 收录占比 %**，自动分级为 `S 四黄核心 / A 二阶四黄 / B 中度拓展 / C 弱相关 / D 不相关排除`。
      - **Step 3 1-gram/2-gram 词根拆解 & 提前否定词包**：按相关性 × 加总搜索量 × 词频排序，自动识别竞品品牌词、跨材质/跨品类冲突词与单品档案排除属性；支持运营一键切换 **`✅ 相关 ↔ 🚫 标为不相关提前否定`** 实时重算整套词库、文案与广告，并支持一键将否定词根/核心词/强竞品双向写入飞书 `🧬 灵犀单品规格与核心词档案`。
      - **Step 4 Ecomtool 文案埋词检测表与埋词顺序蓝图**：自动拉取实时 Title + 五点，按单复数词干口径统计每个高相关词根在 `标题 / ST / 五点 / 详情` 的出现次数，自动拼出不重复 `≤245 Bytes` 后台 ST 补齐串并支持在线改稿即时复检。
      - **Step 5 三批广告投放架构 & 6 表 Excel 一键导出**：首批精选 10–18 个 S/A 级高相关核心词按词根+流量分层建 SP 精准（附市场 CPC、建议出价与版位起步策略：`先不加价` 或轻加 `ROS +10% / TOS +30%`），二批中等流量词组/广泛直挂「提前否定词根包」，三批后期泛词拓流，并内置零依赖 6-Sheet `.xlsx` 导出（竞品确认池 / 全量词库四黄分级 / 词根分析与提前否定 / 二元词根 / Ecomtool 埋词检测表 / 三批广告投放架构）。

Universal Amazon listing data-acquisition, anti-distortion auditing, and single-variable operational action-card engine built on the Six-Information-Sources Standard v2.0 and Five-Step Compounding Loop. Works across both Dingfeng (鼎丰) and Lingxi (灵犀) and supports US (USD) and EU (EUR) marketplaces while enforcing strict company data isolation.

## When to Use

- Auditing or backfilling the Six Information Sources (商品事实, 用户需求, 竞争环境, 搜索与流量, 页面与购买, 经营结果) for one or more Amazon listings.
- Diagnosing abnormal ACOS, CPA, TACOS, Sessions, CTR, CVR, or dynamic sub-category return rates on US or EU listings.
- Checking ad attribution purity (cross-ASIN vs advertised-ASIN orders) before scaling budgets or cutting bids.
- Evaluating Top-of-Search placement CTR (< 5% alert) and placement ACOS arbitrage opportunities.
- Generating single-variable operational action cards with falsifiable 7/14-day KPIs and structured error-cause attribution.

## Hard Guardrails

- Strict Company Data Isolation: Never mix Dingfeng (鼎丰) and Lingxi (灵犀) store data in the same query, workbook, or chat report. Verify the target company and store IDs before pulling data.
- Data Maturity Filter: Always exclude the most recent 2 days (attribution lag window) when evaluating ad performance or triggering optimization cards. Default to a 7-day mature window (T-9 to T-2) with sufficient click and spend volume.
- Currency & Tax Separation: Separate USD (US stores) and EUR (EU stores) into distinct totals and tables. For EU marketplaces, note that EU VAT is already factored into the European operational gross-margin workbook; do not double-deduct VAT or omit it when comparing against US margins.
- Precious-Metal Cost Accuracy: When fetching procurement cost from Yajie Middle Platform (亚杰中台) or financial cost sheets, always pull the full actual landed procurement price (material + labor) for precious-metal SKUs (such as 925 sterling silver or gold). Never substitute processing/labor fee (工费) alone, or simulated pre-ad margin will be artificially inflated and break CPA gates.
- Single-Variable Action Discipline: Never bundle simultaneous changes to main image, price, coupon, and core-keyword bids on the same listing. Change one primary variable per cycle, freeze the other levers, and observe for 7-14 days.

## Step 1: Acquire and Audit the Six Information Sources

Collect data automatically first (Sellfox MCP, SellerSprite MCP, Yajie Middle Platform cost lookup, Drive operational sheets), and mark any unavailable items explicitly for manual backfill rather than guessing. Apply the mandatory anti-distortion checks below before diagnosing:

### 1. 商品事实 (Product Facts)

- Standard Fields: Parent/Child ASIN, pack/pair count, verified material & grade, dimensions/specs, List Price / Coupon / strikethrough price, star rating & review count, target audience & use case.
- Sources: Store backend catalog, Sellfox product list, storefront detail page, Yajie Middle Platform / financial procurement sheet.
- Anti-Distortion Checks:
- Audit every child ASIN individually on multi-variant listings to catch shared-parent title mismatches (for example, child is 18G only while title lists 16G/18G/20G, or an 18-inch chain mislabeled as 12-inch creating false dead stock).
- Flag self-contradictory copy between title, bullets, and real craftsmanship (for example, calling a 316L steel chain 925 silver, or promising "never tarnishes / shower-safe" on oxidized jewelry).
- If any spec conflicts or star rating is < 4.2, mark red and block budget expansion.

### 2. 用户需求 (User Demand & VOC)

- Standard Fields: Buying triggers, selling points, pain points, delight points, 1-3 star review root causes, 30-day return reason breakdown by child ASIN, Voice of the Customer (VOC), competitor praise themes.
- Sources: Seller Central VOC & 30-day return reports (child-SKU drilldown), 1-3 star review transcripts, competitor reviews.
- Anti-Distortion Checks:
- Guard against small-sample 7-day return spikes (for example, 3 returns out of 6 orders); always verify on a 30-day window and drill down to the offending child ASIN before declaring a quality failure.
- Separate "perception gaps fixable via images/copy" from "physical defects requiring factory/packaging upgrades".
- If 30-day return volume breaches the sub-category dynamic red line or review transcripts are missing, prohibit blind image redesigns or budget increases.

### 3. 竞争环境 (Competitive Landscape)

- Standard Fields: Core-keyword page-1 direct competitors vs low-price substitutes, pack price and normalized per-piece/per-pair price of the same material, review moat, brand strength, competitor traffic-word strength, style novelty.
- Sources: SellerSprite MCP reverse-ASIN & related-competitor lookup, core-keyword page-1 snapshots (SIF / ecomtool for manual backfill if needed).
- Anti-Distortion Checks:
- Normalize price per piece/pair within the same material tier so multi-packs are not miscompared against single units.
- When SellerSprite returns no related competitors for new launches or small EU sites, explicitly flag "manual page-1 Top-5 anchor check required" instead of fabricating benchmarks.

### 4. 搜索与流量 (Search & Traffic)

- Standard Fields: Core-keyword monthly search volume & trend, single-ASIN reverse traffic & organic keyword count, organic rank vs page-1 snapshot, placement breakdown (Top of Search / Rest of Search / Product Pages / Off-Amazon), exact-campaign Top-of-Search CTR, search-term spend efficiency, advertised-ASIN attribution purity (本品归因纯度).
- Sources: Sellfox placement & search-term daily reports, Seller Central Purchased Product Report (购买商品报告), SellerSprite MCP keyword tables, ABA weekly reports.
- Anti-Distortion Checks:
- Mandatory Attribution Purity Split: Always separate advertised-ASIN ad orders/sales from other-ASIN ad orders/sales before scaling. Flag red whenever advertised-ASIN ad order share < 50% or advertised-ASIN ad cost rate diverges sharply from blended ACOS.
- Log weekly exact-campaign 3-placement CTR & ACOS (Top / Rest / Product Pages) to separate traffic quality from listing conversion.
- Verify keyword coverage gaps against top competitors via SellerSprite MCP, filtering out brand names and structurally incompatible terms (for example, exclude threadless for internally threaded studs).

### 5. 页面与购买 (Page & Conversion)

- Standard Fields: Mobile above-the-fold title readability (check whether pack count or key spec is truncated), main-image differentiation & subject footprint, secondary-image logic flow, variant-swatch accuracy, Sessions, unit session percentage / order CVR, LQS.
- Sources: Seller Central Business Reports, mobile storefront screenshots, image-by-image audit against page-1 leaders.
- Anti-Distortion Checks:
- Promo / Peak Window Slicing: During Prime Day, Black Friday, or deal windows, split pre-promo vs promo daily averages. Never treat promo-peak CVR or Sessions as the normal baseline.
- Audit main images for expectation traps (for example, loose stones next to earrings implying free extras, or undersized product footprint on mobile).

### 6. 经营结果 (Business & Supply Chain Results)

- Standard Fields: Simulated pre-ad gross margin (based on real procurement cost), Sellfox shipped net profit & margin, TACOS, advertised-ASIN ACOS & CPA, 30-day return/refund rate & unsellable return share (parent + child drilldown), FBA sellable days & inbound stock based on 7-day velocity, launch age & cumulative ad spend.
- Sources: Financial / Yajie Middle Platform procurement cost table, Sellfox profit/ad/inventory reports, EU VAT-adjusted margin sheets.
- Anti-Distortion Checks:
- Flag "inferred cost - pending procurement verification" whenever real procurement cost is missing; never authorize scaling on unverified margins.
- Check child-SKU stockout velocity independently on multi-variant listings so a hero size/color does not stock out and drag down parent ranking.
- Verify ERP category mapping and EU VAT calculation so fees or taxes are neither missed nor double-counted.

## Step 2: Run the 3-Gate Health Check

Evaluate every listing against three hard gates before issuing growth actions (NEVER print an unexplained `"三门全绿"` — always display each gate's measured value and threshold explicitly):

- Gate 1 — Dual-Track Profit Gate (Unit Ad CPA + Parent Full-Chain Net Margin): Red (`🔴`) if mature Parent Net Profit `< $0` OR `CPA > Pre-Ad GP` (or `< 50%` attribution purity with unprofitable cross-ASIN orders) → route to P0 Profit Bleed Control (targeting the worst-efficiency placement among TOS/ROS/PP/Off-Amazon with `clicks >= 15` and naming exact campaigns). Yellow (`🟡`) if Parent Net Margin is `0%–10%` (route via 3-branch check: ① `CPA > GP` -> name bleeding campaigns; ② `<50%` purity on slow child -> pause slow child; ③ `CPA <= GP` & budget already on hero -> forbid cutting profitable ads, fix `<40%` low organic share / main-image CTR / CVR / Coupon squeeze) OR `0.85 * GP < CPA <= GP` OR missing real COGS. Green (`🟢`) if Parent Net Margin `>= 10%` AND `CPA <= 0.85 * GP`. (New launches `<= 45d` with `FBA可售DoS >= 14d`, `7d loss <= $150`, and `CPA <= 1.3 * GP` run as `🟡 P1-新品控损测词` under the `$1,500` 45d circuit breaker.)
- Gate 2 — Tiered Inventory Gate (3/7/14/30-Day Weighted Velocity & `FBA可售DoS` First): Compute weighted daily velocity (falling back to pre-stockout 14d/30d velocity if stocked out or 7d sales drop `> 40%`) and evaluate `FBA可售DoS` separately from `含在途总DoS`. Red (`🔴`) if `FBA可售 = 0` (**immediately pause/close the OOS ad** — never suggest lowering bids on 0 stock!) OR `1 <= FBA可售DoS < 15d` (new launch `< 14d`) (**hard-veto scaling**, control ad spend/bids to prevent stockout + expedite restock). Yellow (`🟡`) if `15d <= FBA可售DoS < 21d` (or peak hero `< 30d` sellable / `< 40–45d` total; or aging overstock `> 120d`) — hold steady, no budget expansion. Green (`🟢`) for scaling ONLY when `FBA可售DoS >= 21d` (and total DoS `>= 35d`; peak hero `>= 30d` sellable & `>= 40–45d` total). For `enabled` zero-stock child ASINs, verify post-stockout (`T-1/T-2`) spend first and apply 3-branch handling: ① sibling hero already in ad group -> pause OOS child only (no handover); ② SKU-specific keyword campaign -> pause campaign until restock; ③ generic-keyword single-child campaign -> hand over to in-stock hero (`DoS >= 21d`).
- Quality & Dynamic Return Gate (Replace One-Size-Fits-All 15% Red Line):
- Sub-Category Dynamic Red Line (calibrated on 246 US parent ASINs / 1.03M units, weighted avg 5.4%; Yellow = P50 x 1.3, Red = MAX(P80, P50 + 3pp)):
- Low-Return Tier: Piercing tools (5.1%), Basic studs (6.0%), Nose/Septum (6.2%), Belly rings (6.3%), Hoops (6.4%), Flat-back/Cartilage (6.7%).
- Mid-Return Tier: Bracelets/Anklets (7.4%), Clip-on/Magnetic (8.7%), Pendant necklaces (10.8%).
- High-Return Tier: Ring enhancers (11.7%), Moissanite studs (12.5%), Regular/Wedding rings (13.4%), Cuban/Basic chains (14.1%), Bridal/Party sets (15.8%).
- 6 High-Return Attribute Tags (T1–T6) & Tag-Stacking Diagnostic:
- Tag each listing for T1 强场景/脉冲 (P50 11.5%), T2 高客单价 >= $20 (P50 10.9% inflection), T3 强尺码敏感 (P50 8.5%), T4 单款孤品 (higher return than multi-pack in flat-back & rings; exception: sub-$11 nose/belly singles), T5 高期待材质验证 (Moissanite 8.1% / 925 silver 4.7%), and T6 卫生/拆封全损 (unsellable 56%–79.5%).
- Tag-Stacking Red Line (Count of T1–T5) when sub-category sample is small: 0–1 tags alert at > 6.5%–7%; 2 tags alert at > 11%; >= 3 tags alert at > 14%–15%.
- T6 Unsellable-Loss Audit: Even if headline return rate is below red line, flag packaging/QC action whenever unsellable return share > 55% (e.g., nose/belly/ear-cuff/bridal) and prioritize transparent see-through tamper-evident packaging.
- Gate 3 Verdict & 3-Condition Return-Spike Filter: Red (`🔴`) if star rating `< 4.2★`, OR 30d return rate `> MAX(P80, P50 + 3.0pp)`, OR short-term return rate passes ALL 3 spike gates (`rate > sub-category P50 AND >= 5.0%` + `window sales >= 50 units [fallback 14d/30d if <50]` + `return units >= 8 AND >= +3.0pp vs 30d`) → auto-pull 1–3★ reviews (`asin_review_list`) and route to P0 VOC / Quality Repair. Yellow (`🟡`) if `4.2★ <= rating < 4.3★`, OR 30d return rate in `(P50 * 1.3, Red]`, OR T6 unsellable share `> 55%`. Green (`🟢`) otherwise.
- New-Launch Circuit Breaker: If a new listing reaches 45 days live with >= $1,500 cumulative ad spend (or EUR equivalent) and still shows organic order share < 35% or negative net profit, trigger a mandatory stop-loss / root-cause kill review.

## Step 3: Route Signals to Single-Variable Action Cards

Match the primary bottleneck to one concrete lever:

- Placement Arbitrage & Off-Amazon Bleed (CTR / Exposure Purification)
- Exact-Campaign Top-of-Search CTR Alert: Flag whenever exact-campaign Top-of-Search CTR is < 5% (Top of Search naturally carries higher click and conversion intent; < 5% signals main-image, price-anchor, or mobile-title friction).
- Two-Way Placement ACOS Rule: Only pursue Top-of-Search arbitrage when sample size is sufficient AND Top-of-Search ACOS is significantly lower than Rest of Search and Product Pages (proving strong top-slot competitiveness and ad efficiency). Action: lower Base Bid + raise Top-of-Search placement modifier, while trimming Product Pages and zero-order Off-Amazon spend.
- Anti-Force-Top Rule: Conversely, if Top-of-Search ACOS is higher than other placements or conversion competitiveness is weak, do not force Top-of-Search bids; keep budget in Rest of Search / Product Pages where unit economics hold.

- Attribution Purity Recovery (Profit Gate)
- Signal: Advertised-ASIN order share < 50%, or ad sales exceed total SKU sales.
- Action: Pull Purchased Product Report, pause or split cross-ASIN leaky campaigns, and migrate exact budgets directly onto the child ASIN that actually converts.

- Campaign-Level Negative Keywords & Keyword Gap Expansion (Exposure)
- Signal: Zero-order search-term spend share > 40%, or SellerSprite competitor keyword gap > 30 relevant terms.
- Action: Never negate globally across all campaigns (a term that fails in SB may convert in SP Broad). Apply campaign-level negatives at 12-16 clicks with 0 advertised-ASIN orders, and immediately negate clear material/body-part mismatches. Expand missing high-intent long-tail terms via isolated single-keyword exact campaigns before bidding on broad head terms.

- Price Anchor & Margin-Safe Adjustment (CVR / Profit)
- Signal: Gross margin drops below 30%-35%, or post-promo price recovery is needed.
- Action: Prefer Coupons over direct List Price cuts to protect strikethrough/reference price history. Step prices back up gradually after promos. Before discounting "slow-moving" stock, audit child labels and titles to rule out false dead stock caused by mislabeling.

- Main-Image Expectation Fix & Physical Packaging QC Loop (CTR / CVR / Returns)
- Signal: Exact Top-of-Search CTR < 5%, dynamic return red-line breach, or T6 unsellable > 55%.
- Action: Remove ambiguous props from the main image and maximize mobile subject fill. For recurring ease-of-use, sizing, or drop complaints, close the loop with physical packaging upgrades (pre-installed silicone pads + spares, ball-grabber tools, oversized butterfly/disc backs for >= 7mm moissanite studs, transparent tamper-evident cards for T6 hygiene items, printed wear/install/sizing cards) rather than relying on bullet-point edits alone.

## Step 4: Output Standardized Action Card & Five-Step Compounding Loop

Every diagnostic output must follow the Five-Step Compounding Loop:

1. Select Single Bottleneck: Bind the listing to a clear mission tag (爆款冲量 / 差异化利润 / 清仓止损) and state the one core contradiction to solve.
2. Upgrade Information Source: Note which of the Six Information Sources were verified vs pending backfill, explicitly distinguishing mature backend ledger data from snapshots or estimates.
3. Write Falsifiable Prediction: Output a single-variable action card with exact execution steps, frozen control variables, and a quantitative 7/14-day KPI target (for example, 14天内精准词顶部 CTR 从 3.4% 提升至 >= 5.0%，同时保持顶部 ACOS <= 22%).
4. Tool Feedback Writeback: On Day 7 and Day 14 (and next-day Sellfox execution check where applicable), write back actual Sellfox/ABA values and assign one mandatory error-cause tag (缺数据 / 逻辑错 / 未执行 / 市场突变 / 有效验证).
5. System Compounding: Once a rule passes >= 2 positive listing validations + 1 negative boundary case, promote it into automated middle-platform alerts or SOPs.

## Gotchas

- Never assume low blended ACOS means a healthy campaign; always verify advertised-ASIN attribution purity first.
- Never apply a uniform 15% return-rate red line across all jewelry sub-categories; always evaluate returns against the dynamic sub-category P50/P80 red line, T1–T6 risk tags, and unsellable-loss share.
- Never apply a uniform < 0.8% overall CTR threshold to Top of Search; exact-campaign Top of Search must be held to the < 5% benchmark.
- Never force Top-of-Search placement modifiers without confirming lower Top-of-Search ACOS on an adequate sample.
- Never mix Dingfeng and Lingxi data, never evaluate immature T-0 / T-1 ad days, and never use labor-only fee (工费) as procurement cost for precious-metal jewelry.
