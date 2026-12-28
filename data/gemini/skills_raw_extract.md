COMPLETED / TASK_COMPLETED

已在打开的 Gemini 对话 `https://gemini.google.com/app/1837cf99ca4b3fbb`（“鼎丰经营中台战略探讨”，共 131 个对话容器 Turn 0–130，未发送或修改任何消息）中，逐字提取全部 4 个最新 SKILL.md 与 2 组核心方法论/表格文本（均已验证展开 `查看更多` 按钮，仅切换为 `收起`、无任何折叠隐藏内容或截断）。

来源与完整性说明：
1. `dingfeng-amazon-ops-review`：取自 **Turn 91**（v2.0 写入技能后的最新完整版，共 10,481 字符，已于 Step 270 实测点击 `查看更多` 无新增内容，未截断）。说明：Gemini Skill 卡片在 DOM `innerText` 中将 YAML frontmatter 的 `name` 与 `description` 渲染为卡片顶部首行名称与描述段落，紧接 `Instructions` 正文（Turn 57 的 Canvas 版本为 v1.0，已被 Turn 91 v2.0 完整覆盖）。
2. `six-info-ops-diagnostic`：取自 **Turn 123**（含二级品类动态退货红线与 T1–T6 属性标签的最新完整版，共 16,381 字符，已于 Step 241 实测点击 `查看更多` 无新增内容，未截断）。
3. `dingfeng-jewelry-selection-v2`：取自 **Turn 122**（含 T1–T6 风险标签叠加打分与真实类目不可售占比的最新完整版，共 10,683 字符，已于 Step 270 实测点击 `查看更多` 无新增内容，未截断）。
4. `dingfeng-dev-radar`：取自 **Turn 127**（共 11,329 字符，已于 Step 272 验证展开状态无隐藏文本，未截断）。
5. 《六类信息输入标准与五步复利闭环 v2.0》完整表格：同时附上 **Turn 90**（完整六类信息分项规范 + 五步复利闭环表格）与 **Turn 91**（写入 Skill 后的 v2.0 汇总表格与五步闭环），均未截断。
6. “亚声威格 8 条开发铁律” + “5 个结构性盲区”全文：取自 **Turn 125**（完整原文，未截断）。

===== SKILL: dingfeng-amazon-ops-review =====
[Source: Turn 91 | Truncated: No (verified 查看更多 in Step 270)]

dingfeng-amazon-ops-review
Run Dingfeng's recurring US Amazon operational review and generate the standardized Excel control tower workbook following the Six-Information-Sources Input Standard (v2.0) and Five-Step Compounding Loop. Use whenever the user asks for weekly or periodic Dingfeng operations review, ASIN or listing operational analysis, Sellfox and SellerSprite data sync, Six-Information-Sources backfill, 3-Gate health check, Top-of-Search CTR diagnostics, or updating the Dingfeng operational analysis spreadsheet in Google Drive.

Instructions

dingfeng-amazon-ops-review

Standardize Dingfeng's recurring US Amazon operational review by combining live Sellfox MCP internal metrics, live SellerSprite MCP storefront metrics, and Google Drive baseline templates into a formula-validated Excel workbook governed by the Six-Information-Sources Input Standard (v2.0), 3-Gate Health Check, and Five-Step Compounding Loop.

When to Use

The user asks to run a weekly, biweekly, or ad-hoc operational review for Dingfeng's active Amazon US products.
The user asks to update or backfill the operational analysis spreadsheet (运营分析-listing管理) using Sellfox and SellerSprite data.
The user wants a 3-Gate health check (unit profit, inventory safety, rating/returns), Top-of-Search exact-campaign CTR diagnostics, or multi-variant child-SKU return and stockout diagnostics.

Six-Information-Sources Input Standard (六类信息输入标准 v2.0)

Deduplication Principle (口径去重原则):

竞争环境 owns competitor assortment & pricing anchors;
搜索与流量 owns demand pool, our ranking position, & placement-level ad traffic;
经营结果 owns financial & supply hard constraints.

Every information source routes directly to Exposure (曝光) / CTR (点击率) / CVR (转化率) single-variable actions and requires 14-day write-back verification.

模块	标准字段（去重单口径）	数据来源与频率	主要指向动作	AI 主导边界 vs 人工决策边界	缺数 / 异常触发规则
1. 商品事实	父/子ASIN、件数/对数、真实材质与牌号、尺寸/规格、标价与券/划线价、星级与评分量、面向客户人群与用途	店铺后台商品表、供应链材质凭证、亚马逊前台详情页（上新/改版必核；每周自动巡检）	曝光（防属性错词）、转化率（防预期差）	AI：自动比对标题/五点/变体图与实物口径冲突，标记多变体共用文案风险；人：确认实物工艺、材质凭证、真实卖点与适用人群边界	标题/五点/副图任一规格冲突或评分 < 4.2，立即标红并禁扩量
2. 用户需求	买点、卖点、痛点、痒点、爽点；本品1–3星差评归因、退货原因分布、VOC买家之声、竞品高赞场景与社媒反馈	卖家后台VOC/退货报告、本品及竞品评论原文、海外社媒真实评论、优秀Listing卖点（每周退货/VOC；大改图前专项深挖）	点击率（提炼首屏卖点）、转化率（副图/改品）	AI：按子体聚类1–3星差评与退货原因，输出痛点占比与竞品好评爽点对照；人：判断痛点属于“改图能解的认知差”还是“必须找工厂改的品控硬伤”	30天退货件数异常或差评原文缺失，禁止直接改图或加预算
3. 竞争环境	核心词首页直接竞品 vs 低价替代款；整套价与同材质每件/对单价、评价量与品牌壁垒、对手流量词强度、款式新颖度	美国站核心词首页快照、卖家精灵单ASIN词表与页面评分（LQS）（每周核心词快照；竞品异动即时复核）	点击率（首图区分度）、转化率（定价与锚点）	AI：自动抓首页快照，按材质/件数/用途分组计算同材质单价并标出低价替代锚点；人：判断买家为何选便宜畅销款、我方有无理由不跟价及审美取舍	同页直接竞品降价/断货或新爆款进前5，触发竞品复核卡
4. 搜索与流量	核心词月搜索量与趋势、单ASIN反查流量词/自然词数、自然观测位与首页快照位、广告位分布（顶部/其余/详情页）、精准活动搜索结果顶部（Top of Search）CTR、ABA点击与转化份额	亚马逊ABA周报、赛狐广告位/搜索词日报、卖家精灵反查词表（周报ABA/词表；广告位与搜索词周二/五）	曝光（拓词/卡位/否词）、点击率（分版位诊断）	AI：监控流量词缺口、自然位异动、分版位CTR/CPA与7/14/30天否词候选；人：决定核心词卡位优先级、泛词保留与跨词族否词放行	ABA点击份额领先但转化份额落后直接竞品 > 2pp，强制路由至页面转化排查；精准活动Top of Search CTR 显著低于同词类目均值时，直接触发主图/标题重构动作卡
5. 页面与购买	手机端首屏标题可读性（件数/核心规格是否被截断）、主图差异化与间距、副图逻辑顺序、变体切换对应度、Sessions与订单/Session CVR	后台业务报告（Sessions/CVR）、手机端前台截图、主副图逐张核验（每周CVR；改版前后14天对照）	点击率（主图/标题）、转化率（副图/视频/变体）	AI：对照同页Top竞品逐张检查主副图信息缺口（尺寸标尺、配件清单、佩戴效果）；人：审美取舍、决定首图与前3张副图表达顺序及单变量A/B测试方案	单次改图/改标题只动一个变量，同步冻结价格/券/主词出价对照14天
6. 经营结果	标价模拟广告前毛利、赛狐发货口径广告后净利率、广告费率与本品口径ACOS/CPA、退货退款率（含多变体子体退货钻取）、按近7天日销算FBA可售天数、在途交期与现金占款	财务毛利表（01US/02US）、赛狐利润与广告日报、FBA库存与供应链排期表（周一/周四库存；每周利润/广告闸门）	全动作生死闸门（决定放量/降价/清仓/新品熔断）	AI：按本品归因重算ACOS/CPA、按近7天流速预警断货、校验CPA是否击穿毛利与新品45天熔断线；人：设定链接任务标签（爆款冲量/差异化利润/清仓），审批跨品/断货期例外	CPA > 广告前毛利 或 近7天可售天数 < 补货交期 硬性拦截加预算；新品上架满45天且累计广告消耗达 $1,500 仍满足自然单 < 35% 或 CVR 不达标，触发硬熔断清仓

Five-Step Compounding Loop (五步复利闭环与动作卡回写规范)

1. 选择课题：从异常指标中挑出最值钱的单一瓶颈并绑定产品任务标签（爆款/利润/清仓），明确“只解一个核心矛盾”。
2. 升级信息源：按六类规范只补该课题缺失的关键证据，严格区分单次快照、购买角标、第三方估算、ABA 与后台账，杜绝把跨品订单当本品、把广告前毛利当净利。
3. 写作验证：落笔写清判断逻辑、单变量动作、前置闸门与 14 天可证伪定量预测值（如 ABA 转化份额从 8.2% → 10%+），拒绝模糊的“优化主图/控 ACOS”。
4. 工具反馈：执行后第 7/14 天拉取赛狐/ABA 真实值回写结果，并强制标注错因分类（必选其一：缺数据 / 逻辑错 / 未执行 / 外部突变）。
5. 复利体系：经至少 2 个不同链接正例 + 1 个反例边界验证有效的经验，升级为中台自动预警规则或 SOP（如写入 Kill List 或路由引擎）。

Execution Steps

1. Load Baseline and Product Scope

Locate the latest operational workbook in Google Drive under 鼎丰AI中台/02_最新运营与选品输出 (or use a newly uploaded workbook if provided in the turn).
Extract the active parent ASINs, main child ASINs, SKUs, and simulated pre-ad gross profit (from 01US-产品毛利 and 02US-产品毛利).
Anchor date windows to the current date: pull the latest completed 7-day window for short-term velocity/ad efficiency and the latest 30-day window for return rate and margin stability.

2. Pull Live Internal Data via Sellfox MCP

Connect to https://api-mcp.sellfox.com/mcp (Streamable HTTP) using the user's X-MCP-Key header (never echo credentials in chat; ask only if unavailable).
Call sf_discover and sf_describe to obtain current contract_version values before calling sf_execute, and keep at least 250ms between calls to the same endpoint.
Query get_shop_page_list to confirm active US shop IDs (typically DFJH-01-US and DFJH-02-US, passed as string IDs in shop_id_list).
Query get_product_analyze_list with sub_type: 0 and merge_asin: false:
- Parent ASIN level (dim_type: 2) for 7-day and 30-day sales, net revenue, ad spend, ACOS, CPA, order CVR, profit, profit rate, return units, and return rate.
- Main child ASIN level (dim_type: 1) for live FBA available stock, inbound receiving, in-transit units, and days of cover.
- Child-SKU drilldown (dim_type: 1, filtered by parentAsin) for any multi-variant hero listing with return rate >= 15% or variant count >= 20 to isolate bleeding or stockout child ASINs.
Query get_sp_campaign_list and get_sp_ad_product_list (state: "enabled") to map each main ASIN to its live SP campaign names, daily budgets, and placement-level CTR (especially exact-match Top of Search CTR when available) so action cards cite exact campaigns.

3. Pull Live Storefront Data via SellerSprite MCP

Connect to https://mcp.sellersprite.com/v2/mcp (Streamable HTTP) with the user's secret-key header (initialize first to capture Mcp-Session-Id).
Batch-call asin_detail (marketplace: "US", asins: [...], up to 20 ASINs per call) to refresh live star rating, review count, LQS, BSR, price, and estimated monthly sales.

4. Build the Standardized Excel Workbook

Generate the .xlsx workbook (preserving historical reference sheets and the 六类信息规范 tab from the baseline) with three core analytical sheets at the front:

全13款经营总览与三道闸门 (Sheet 1, Executive Control Tower)
- Place a live-sync status banner and dynamic KPI summary cards (SUM, COUNTIF) at the top.
- Include dynamic Excel formulas for Ad Spend Rate (=IF(I>0,J/I,0)), Per-Order Ad P&L (=IF(ISNUMBER(O),O-N,"待补")), and the 3 Gates:
  - Gate 1 (Unit Profit): Red if CPA > pre-ad GP, Yellow if CPA > 0.85 * pre-ad GP or cost missing, Green otherwise.
  - Gate 2 (Inventory Safety): Red if FBA available = 0 or days < 25, Yellow if days < 45, Green otherwise.
  - Gate 3 (Rating & Returns): Red if rating < 4.2 or 30d return rate >= 15%, Yellow if returns >= 100 or return rate >= 10%, Green otherwise.
  - Overall Priority: P0-立即止血 (stockout, days < 10, return rate >= 20%, or CPA > GP combined with rating < 4.2 or days < 25), P1-闸门修复 (any other red/yellow profit gate), P2-稳步扩量 (healthy across gates).
- Add a clustered bar chart below the totals row comparing 7-day CPA vs Pre-Ad Simulated GP.

13款六类信息全量回填 (Sheet 2, Action-First Six-Info Matrix)
- Lock column order so Column D is always 单一变量优先动作卡（前置D列 · 分行执行清单） and freeze panes at E4:
  - A: Original Row | B: Product & Main ASIN | C: Priority (linked via formula from Sheet 1) | D: Action Card | E: 14-Day Verifiable KPIs | F: Primary Route (曝光/CTR/CVR) | G: Core Keyword & Rank | H-M: Six Information Sources (1.商品事实, 2.用户需求, 3.竞争环境, 4.搜索与流量, 5.页面与购买, 6.经营结果) | N: Sync Status.
- Format Column D with each action item on its own line (\n) using numbered priority tags (e.g. 【P0-1 ...】, 【P0-2 ...】), naming exact Sellfox SP campaigns, daily budgets, bleeding child ASINs, and specific bid/budget/restock targets.
- Auto-size row heights generously based on wrapped line count so no text clips.

爆款子体退货与断码诊断 (Sheet 3, Multi-Variant Drilldown)
- List Top 12 high-return or negative-profit child ASINs for high-return parents and Top 12 sales/stockout-risk child ASINs for multi-size parents, with SKU-level actions.

六类信息规范 (Sheet 4, Reference Standard)
- Keep the v2.0 Six-Information-Sources standard and Five-Step Compounding Loop embedded as a reference tab so human operators and AI share identical field definitions and trigger rules.

5. Verify, Deliver, and Archive

Recalculate formulas with LibreOffice (libreoffice --headless --convert-to xlsx), verify zero formula errors (#REF!, #DIV/0!, #VALUE!, #NAME?, #N/A), render PNG previews of the front sheets, and visually check layout before delivery.
Present the workbook to the user and upload the dated latest copy to Google Drive under 鼎丰AI中台/02_最新运营与选品输出 when archiving is requested.
In chat, highlight only the highest-impact period-over-period shifts: new stockouts, ad campaigns burning cash on out-of-stock or negative-margin SKUs, bleeding child ASINs, Top-of-Search CTR anomalies, and green-light scaling opportunities.

Gotchas

Never execute live ad write operations without explicit approval: Sellfox MCP exposes SP/SB write tools (edit_sp_campaign, edit_sp_ad_product, create_sp_negative_keyword_targeting), so always present the exact change list first and wait for confirmation before modifying live ads.
Never echo secrets: Do not print Sellfox X-MCP-Key, App Secret, or SellerSprite secret-key in chat or inside workbook cells.
Sellfox shop_id_list type: Pass shop IDs as strings (["528130", "619382"]), not integers, and read product metrics from row["fieldsMap"][metric]["currValue"].
Single-SKU ad attribution distortion: On multi-variant parents (such as 50+ size rings), parent ad spend often lands on the hero child ASIN and makes that child look deeply negative while sibling sizes show 35%-50% profit; always evaluate profit at parent level first and use child level for return rate and size stockout checks.
===== END =====

===== SKILL: six-info-ops-diagnostic =====
[Source: Turn 123 | Truncated: No (verified 查看更多 in Step 241)]

six-info-ops-diagnostic
Acquire, validate, and diagnose Amazon listings using the Six-Information-Sources Standard v2.0 (六类信息输入标准 v2.0) and Five-Step Compounding Loop. Use whenever the user asks to collect or audit the six information sources, run a listing diagnostic, check ad attribution purity, analyze placement-level CTR/ACOS arbitrage, audit multi-variant copy or dynamic sub-category returns and high-return risk tags, calculate real procurement margin (including precious metals and EU VAT), generate single-variable operational action cards, or perform Amazon operations troubleshooting for Dingfeng (鼎丰) or Lingxi (灵犀) across US and EU marketplaces.

Instructions

six-info-ops-diagnostic

Universal Amazon listing data-acquisition, anti-distortion auditing, and single-variable operational action-card engine built on the Six-Information-Sources Standard v2.0 and Five-Step Compounding Loop. Works across both Dingfeng (鼎丰) and Lingxi (灵犀) and supports US (USD) and EU (EUR) marketplaces while enforcing strict company data isolation.

When to Use

Auditing or backfilling the Six Information Sources (商品事实, 用户需求, 竞争环境, 搜索与流量, 页面与购买, 经营结果) for one or more Amazon listings.
Diagnosing abnormal ACOS, CPA, TACOS, Sessions, CTR, CVR, or dynamic sub-category return rates on US or EU listings.
Checking ad attribution purity (cross-ASIN vs advertised-ASIN orders) before scaling budgets or cutting bids.
Evaluating Top-of-Search placement CTR (< 5% alert) and placement ACOS arbitrage opportunities.
Generating single-variable operational action cards with falsifiable 7/14-day KPIs and structured error-cause attribution.

Hard Guardrails

Strict Company Data Isolation: Never mix Dingfeng (鼎丰) and Lingxi (灵犀) store data in the same query, workbook, or chat report. Verify the target company and store IDs before pulling data.
Data Maturity Filter: Always exclude the most recent 2 days (attribution lag window) when evaluating ad performance or triggering optimization cards. Default to a 7-day mature window (T-9 to T-2) with sufficient click and spend volume.
Currency & Tax Separation: Separate USD (US stores) and EUR (EU stores) into distinct totals and tables. For EU marketplaces, note that EU VAT is already factored into the European operational gross-margin workbook; do not double-deduct VAT or omit it when comparing against US margins.
Precious-Metal Cost Accuracy: When fetching procurement cost from Yajie Middle Platform (亚杰中台) or financial cost sheets, always pull the full actual landed procurement price (material + labor) for precious-metal SKUs (such as 925 sterling silver or gold). Never substitute processing/labor fee (工费) alone, or simulated pre-ad margin will be artificially inflated and break CPA gates.
Single-Variable Action Discipline: Never bundle simultaneous changes to main image, price, coupon, and core-keyword bids on the same listing. Change one primary variable per cycle, freeze the other levers, and observe for 7-14 days.

Step 1: Acquire and Audit the Six Information Sources

Collect data automatically first (Sellfox MCP, SellerSprite MCP, Yajie Middle Platform cost lookup, Drive operational sheets), and mark any unavailable items explicitly for manual backfill rather than guessing. Apply the mandatory anti-distortion checks below before diagnosing:

1. 商品事实 (Product Facts)

Standard Fields: Parent/Child ASIN, pack/pair count, verified material & grade, dimensions/specs, List Price / Coupon / strikethrough price, star rating & review count, target audience & use case.
Sources: Store backend catalog, Sellfox product list, storefront detail page, Yajie Middle Platform / financial procurement sheet.
Anti-Distortion Checks:
- Audit every child ASIN individually on multi-variant listings to catch shared-parent title mismatches (for example, child is 18G only while title lists 16G/18G/20G, or an 18-inch chain mislabeled as 12-inch creating false dead stock).
- Flag self-contradictory copy between title, bullets, and real craftsmanship (for example, calling a 316L steel chain 925 silver, or promising "never tarnishes / shower-safe" on oxidized jewelry).
- If any spec conflicts or star rating is < 4.2, mark red and block budget expansion.

2. 用户需求 (User Demand & VOC)

Standard Fields: Buying triggers, selling points, pain points, delight points, 1-3 star review root causes, 30-day return reason breakdown by child ASIN, Voice of the Customer (VOC), competitor praise themes.
Sources: Seller Central VOC & 30-day return reports (child-SKU drilldown), 1-3 star review transcripts, competitor reviews.
Anti-Distortion Checks:
- Guard against small-sample 7-day return spikes (for example, 3 returns out of 6 orders); always verify on a 30-day window and drill down to the offending child ASIN before declaring a quality failure.
- Separate "perception gaps fixable via images/copy" from "physical defects requiring factory/packaging upgrades".
- If 30-day return volume breaches the sub-category dynamic red line or review transcripts are missing, prohibit blind image redesigns or budget increases.

3. 竞争环境 (Competitive Landscape)

Standard Fields: Core-keyword page-1 direct competitors vs low-price substitutes, pack price and normalized per-piece/per-pair price of the same material, review moat, brand strength, competitor traffic-word strength, style novelty.
Sources: SellerSprite MCP reverse-ASIN & related-competitor lookup, core-keyword page-1 snapshots (SIF / ecomtool for manual backfill if needed).
Anti-Distortion Checks:
- Normalize price per piece/pair within the same material tier so multi-packs are not miscompared against single units.
- When SellerSprite returns no related competitors for new launches or small EU sites, explicitly flag "manual page-1 Top-5 anchor check required" instead of fabricating benchmarks.

4. 搜索与流量 (Search & Traffic)

Standard Fields: Core-keyword monthly search volume & trend, single-ASIN reverse traffic & organic keyword count, organic rank vs page-1 snapshot, placement breakdown (Top of Search / Rest of Search / Product Pages / Off-Amazon), exact-campaign Top-of-Search CTR, search-term spend efficiency, advertised-ASIN attribution purity (本品归因纯度).
Sources: Sellfox placement & search-term daily reports, Seller Central Purchased Product Report (购买商品报告), SellerSprite MCP keyword tables, ABA weekly reports.
Anti-Distortion Checks:
- Mandatory Attribution Purity Split: Always separate advertised-ASIN ad orders/sales from other-ASIN ad orders/sales before scaling. Flag red whenever advertised-ASIN ad order share < 50% or advertised-ASIN ad cost rate diverges sharply from blended ACOS.
- Log weekly exact-campaign 3-placement CTR & ACOS (Top / Rest / Product Pages) to separate traffic quality from listing conversion.
- Verify keyword coverage gaps against top competitors via SellerSprite MCP, filtering out brand names and structurally incompatible terms (for example, exclude threadless for internally threaded studs).

5. 页面与购买 (Page & Conversion)

Standard Fields: Mobile above-the-fold title readability (check whether pack count or key spec is truncated), main-image differentiation & subject footprint, secondary-image logic flow, variant-swatch accuracy, Sessions, unit session percentage / order CVR, LQS.
Sources: Seller Central Business Reports, mobile storefront screenshots, image-by-image audit against page-1 leaders.
Anti-Distortion Checks:
- Promo / Peak Window Slicing: During Prime Day, Black Friday, or deal windows, split pre-promo vs promo daily averages. Never treat promo-peak CVR or Sessions as the normal baseline.
- Audit main images for expectation traps (for example, loose stones next to earrings implying free extras, or undersized product footprint on mobile).

6. 经营结果 (Business & Supply Chain Results)

Standard Fields: Simulated pre-ad gross margin (based on real procurement cost), Sellfox shipped net profit & margin, TACOS, advertised-ASIN ACOS & CPA, 30-day return/refund rate & unsellable return share (parent + child drilldown), FBA sellable days & inbound stock based on 7-day velocity, launch age & cumulative ad spend.
Sources: Financial / Yajie Middle Platform procurement cost table, Sellfox profit/ad/inventory reports, EU VAT-adjusted margin sheets.
Anti-Distortion Checks:
- Flag "inferred cost - pending procurement verification" whenever real procurement cost is missing; never authorize scaling on unverified margins.
- Check child-SKU stockout velocity independently on multi-variant listings so a hero size/color does not stock out and drag down parent ranking.
- Verify ERP category mapping and EU VAT calculation so fees or taxes are neither missed nor double-counted.

Step 2: Run the 3-Gate Health Check

Evaluate every listing against three hard gates before issuing growth actions:

Profit Gate: Compare CPA vs Simulated Pre-Ad Gross Margin. If CPA > Pre-Ad Margin (negative ad unit economics) or Advertised-ASIN Order Share < 50%, block scaling and route to P0 Profit Bleed Control.
Inventory Gate: Compare 7-day velocity FBA sellable days vs restock lead time. If sellable days < lead time (or hero child SKU is near stockout), block scaling and route to P0 Stockout Defense (cut broad/auto budget 30%-50% to protect organic rank while expediting restock). Also flag > 120d overstock red light on aging SKUs.
Quality & Dynamic Return Gate (Replace One-Size-Fits-All 15% Red Line):
- Sub-Category Dynamic Red Line (calibrated on 246 US parent ASINs / 1.03M units, weighted avg 5.4%; Yellow = P50 x 1.3, Red = MAX(P80, P50 + 3pp)):
  - Low-Return Tier: Piercing tools (5.1%), Basic studs (6.0%), Nose/Septum (6.2%), Belly rings (6.3%), Hoops (6.4%), Flat-back/Cartilage (6.7%).
  - Mid-Return Tier: Bracelets/Anklets (7.4%), Clip-on/Magnetic (8.7%), Pendant necklaces (10.8%).
  - High-Return Tier: Ring enhancers (11.7%), Moissanite studs (12.5%), Regular/Wedding rings (13.4%), Cuban/Basic chains (14.1%), Bridal/Party sets (15.8%).
- 6 High-Return Attribute Tags (T1–T6) & Tag-Stacking Diagnostic:
  - Tag each listing for T1 强场景/脉冲 (P50 11.5%), T2 高客单价 >= $20 (P50 10.9% inflection), T3 强尺码敏感 (P50 8.5%), T4 单款孤品 (higher return than multi-pack in flat-back & rings; exception: sub-$11 nose/belly singles), T5 高期待材质验证 (Moissanite 8.1% / 925 silver 4.7%), and T6 卫生/拆封全损 (unsellable 56%–79.5%).
  - Tag-Stacking Red Line (Count of T1–T5) when sub-category sample is small: 0–1 tags alert at > 6.5%–7%; 2 tags alert at > 11%; >= 3 tags alert at > 14%–15%.
  - T6 Unsellable-Loss Audit: Even if headline return rate is below red line, flag packaging/QC action whenever unsellable return share > 55% (e.g., nose/belly/ear-cuff/bridal) and prioritize transparent see-through tamper-evident packaging.
- If 30-day return rate breaches the dynamic sub-category/tag red line OR star rating < 4.2, route to P0 VOC / Quality Repair (drilling down to offending child ASINs first).
New-Launch Circuit Breaker: If a new listing reaches 45 days live with >= $1,500 cumulative ad spend (or EUR equivalent) and still shows organic order share < 35% or negative net profit, trigger a mandatory stop-loss / root-cause kill review.

Step 3: Route Signals to Single-Variable Action Cards

Match the primary bottleneck to one concrete lever:

Placement Arbitrage & Off-Amazon Bleed (CTR / Exposure Purification)
- Exact-Campaign Top-of-Search CTR Alert: Flag whenever exact-campaign Top-of-Search CTR is < 5% (Top of Search naturally carries higher click and conversion intent; < 5% signals main-image, price-anchor, or mobile-title friction).
- Two-Way Placement ACOS Rule: Only pursue Top-of-Search arbitrage when sample size is sufficient AND Top-of-Search ACOS is significantly lower than Rest of Search and Product Pages (proving strong top-slot competitiveness and ad efficiency). Action: lower Base Bid + raise Top-of-Search placement modifier, while trimming Product Pages and zero-order Off-Amazon spend.
- Anti-Force-Top Rule: Conversely, if Top-of-Search ACOS is higher than other placements or conversion competitiveness is weak, do not force Top-of-Search bids; keep budget in Rest of Search / Product Pages where unit economics hold.

Attribution Purity Recovery (Profit Gate)
- Signal: Advertised-ASIN order share < 50%, or ad sales exceed total SKU sales.
- Action: Pull Purchased Product Report, pause or split cross-ASIN leaky campaigns, and migrate exact budgets directly onto the child ASIN that actually converts.

Campaign-Level Negative Keywords & Keyword Gap Expansion (Exposure)
- Signal: Zero-order search-term spend share > 40%, or SellerSprite competitor keyword gap > 30 relevant terms.
- Action: Never negate globally across all campaigns (a term that fails in SB may convert in SP Broad). Apply campaign-level negatives at 12-16 clicks with 0 advertised-ASIN orders, and immediately negate clear material/body-part mismatches. Expand missing high-intent long-tail terms via isolated single-keyword exact campaigns before bidding on broad head terms.

Price Anchor & Margin-Safe Adjustment (CVR / Profit)
- Signal: Gross margin drops below 30%-35%, or post-promo price recovery is needed.
- Action: Prefer Coupons over direct List Price cuts to protect strikethrough/reference price history. Step prices back up gradually after promos. Before discounting "slow-moving" stock, audit child labels and titles to rule out false dead stock caused by mislabeling.

Main-Image Expectation Fix & Physical Packaging QC Loop (CTR / CVR / Returns)
- Signal: Exact Top-of-Search CTR < 5%, dynamic return red-line breach, or T6 unsellable > 55%.
- Action: Remove ambiguous props from the main image and maximize mobile subject fill. For recurring ease-of-use, sizing, or drop complaints, close the loop with physical packaging upgrades (pre-installed silicone pads + spares, ball-grabber tools, oversized butterfly/disc backs for >= 7mm moissanite studs, transparent tamper-evident cards for T6 hygiene items, printed wear/install/sizing cards) rather than relying on bullet-point edits alone.

Step 4: Output Standardized Action Card & Five-Step Compounding Loop

Every diagnostic output must follow the Five-Step Compounding Loop:

1. Select Single Bottleneck: Bind the listing to a clear mission tag (爆款冲量 / 差异化利润 / 清仓止损) and state the one core contradiction to solve.
2. Upgrade Information Source: Note which of the Six Information Sources were verified vs pending backfill, explicitly distinguishing mature backend ledger data from snapshots or estimates.
3. Write Falsifiable Prediction: Output a single-variable action card with exact execution steps, frozen control variables, and a quantitative 7/14-day KPI target (for example, 14天内精准词顶部 CTR 从 3.4% 提升至 >= 5.0%，同时保持顶部 ACOS <= 22%).
4. Tool Feedback Writeback: On Day 7 and Day 14 (and next-day Sellfox execution check where applicable), write back actual Sellfox/ABA values and assign one mandatory error-cause tag (缺数据 / 逻辑错 / 未执行 / 市场突变 / 有效验证).
5. System Compounding: Once a rule passes >= 2 positive listing validations + 1 negative boundary case, promote it into automated middle-platform alerts or SOPs.

Gotchas

Never assume low blended ACOS means a healthy campaign; always verify advertised-ASIN attribution purity first.
Never apply a uniform 15% return-rate red line across all jewelry sub-categories; always evaluate returns against the dynamic sub-category P50/P80 red line, T1–T6 risk tags, and unsellable-loss share.
Never apply a uniform < 0.8% overall CTR threshold to Top of Search; exact-campaign Top of Search must be held to the < 5% benchmark.
Never force Top-of-Search placement modifiers without confirming lower Top-of-Search ACOS on an adequate sample.
Never mix Dingfeng and Lingxi data, never evaluate immature T-0 / T-1 ad days, and never use labor-only fee (工费) as procurement cost for precious-metal jewelry.
===== END =====

===== SKILL: dingfeng-jewelry-selection-v2 =====
[Source: Turn 122 | Truncated: No (verified 查看更多 in Step 270)]

dingfeng-jewelry-selection-v2
Evaluate and audit Amazon US jewelry product development proposals using the Dingfeng and Lingxi Jewelry High-Win-Rate Sniping 2.1 methodology. Use whenever the user asks to evaluate a new jewelry product idea, test a product against the Kill List, audit a selection proposal, calculate jewelry unit economics and break-even TACOS, check variation matrix discipline, score high-return attribute tags, or run a go/no-go decision on earrings, rings, necklaces, bracelets, body piercing jewelry, or smart-ring accessories.

Instructions

dingfeng-jewelry-selection-v2

Run a structured, data-grounded go/no-go product selection audit for Amazon US jewelry using the Dingfeng and Lingxi 2.1 methodology (calibrated against Yajie Group's US jewelry parent ASINs, including the 246-ASIN / 1.03M-unit 90-day mature sub-category benchmark, and backtested on Dingfeng's live parent ASINs).

When to Use

Evaluating one or more new Amazon US jewelry product proposals (with or without factory COGS).
Screening candidate niches against the Jewelry Kill List and High-Return Attribute Tags (T1–T6) before investing in tooling, samples, or initial FBA stock.
Stress-testing pricing, gross margin, break-even TACOS, return-loss reserve, and variation depth for earrings, rings, necklaces, bracelets, piercing jewelry, or wearable-hardware accessories.
Auditing whether a newly launched product (30 to 45 days live) should scale, iterate, or trigger the circuit breaker.

Steps

1. Gather Live Market Evidence

Query live US market demand, top competitors, pricing, monthly sales, review density, and keyword purchase rates via SellerSprite MCP (initialize a session first, then call keyword/product tools) or web search. Never rely on static assumptions alone when live US Amazon pricing and search volume are available.

2. Classify the Track (3-Track Routing)

Assign each proposal to one of three tracks, because conversion and variation thresholds differ sharply by track:

Track 1 (Top Priority): Hardware-Ecosystem Accessory Blue Ocean. Jewelry-style accessories riding a fast-growing smart wearable ecosystem (such as Oura Ring Gen 3/4/5 stacking rings or protective covers). High price ($19.99 to $29.99), lower CPC, tolerates lower CVR (5%+) if TACOS stays at or below 16% and net margin exceeds 22%.
Track 2 (Core Engine): Mature Red-Ocean Self-Driven Sniping. Large established jewelry categories entered via a dual-gene combination: at least one physical pain-point anchor (hypoallergenic surgical steel/titanium, flat-back sleep comfort, clip-on/magnetic non-pierced, body piercing, or real 925 sterling silver) PLUS a multi-pack/stack bundle (3 to 25 pieces) that locks return rate below 5%.
Track 3 (Restricted Exception): Dual-Pain-Point Material Upgrade. High-ticket ($19.99 to $32.99) material-upgraded classics (such as all-titanium lightweight + moissanite men's band). Allowed only when solving two clear pain points simultaneously and strictly capping size variants.

3. Screen Against Kill List 1.0 (Veto Gates)

Check all six veto rules before calculating profit. Any unqualified hit triggers a Reject or Mandatory Redesign:

KILL 01 (Generic Plated Hoops/Studs): Reject standard 14K gold-plated huggies, plain hoops, or basic CZ studs with no functional pain-point anchor (90-day live benchmark confirms hoops have the lowest core-category net margin at 6.9% P50 and 18.9% TACOS).
KILL 02 (Late Me-Too Flat-Back Earrings): Reject standard 3 to 15 pair flat-back sets without a sharp audience cut (such as girls/kids sensitive ears) or oversized visual pack differentiation (25+ pieces).
KILL 03 (High-SKU Sized Rings & Fake Bridal Sets): Reject multi-size (Size 6 to 14) rings and fake travel wedding sets due to 10% to 32% sizing return rates and 90 to 248 day inventory drag. Exceptions: Track 1 hardware-ecosystem rings (with strict size-guide/fit QA), non-sized toe/adjustable rings, or Track 3 dual-pain-point bands capped at 20 to 25 core SKUs (cutting tail sizes).
KILL 04 (Sub-$9.99 Low-Ticket Grind): Reject non-consumable items priced below $9.99 (insufficient ad margin under FBA fees). Target launch band: $12.99 to $19.99 for Track 2, $19.99 to $29.99 for Track 1 and Track 3.
KILL 05 (Moissanite Pseudo-Premium & Fragile Threading): Reject moissanite on generic hoops, studs, or belly rings where shoppers resist paying a premium, and reject mechanically fragile piercing closures (such as poorly machined internally threaded nose rings) prone to sub-4.1 star ratings.
KILL 06 (45-Day Launch Circuit Breaker): Cap initial test ad spend at $1,500 over 30 to 45 days. If natural order share fails to cross 35% (target 53%+) or CVR falls below track floor, halt ads and liquidate instead of restocking.

4. Score High-Return Attribute Tags (T1–T6) & Sub-Category Benchmarks

Never apply a flat 15% return assumption. Tag every candidate against the 6 empirical return-risk drivers calibrated on 234 pure jewelry parent ASINs (1.01M units):

T1 强场景/脉冲型 (Occasion / Event-Driven — Bridal, Prom, Party, Gift Sets): P50 11.5% / P80 14.9% (2.9x daily wear's 4.0%). Requires strict stock-depth cap and tamper-evident seal to curb post-event wardrobing.
T2 高客单价 (High Price >= $20 Inflection): P50 jumps from 4.2%–4.8% ($10–$19.99) to 10.9% / P80 20.1% at >= $20. Shoppers under $15 rarely bother returning; crossing $20 activates return intent (requires >= 10% return-loss reserve, offset by higher margin cushion).
T3 强尺码敏感 (Hard Size-Sensitive — Ring Size, Chain Length, Wrist Fit): P50 8.5% / P80 12.8% vs 4.1% free-size. Requires cutting tail sizes (<= 15–25 core SKUs), adding extender chains/adjustable fits, and real-measurement sizing cards.
T4 单款孤品 (Single-Item vs Multi-Pack Buffer): Single-item listings lack defect/fit tolerance. Proven strongly in flat-back piercing (Single P80 5.3% / 9.2% margin vs Multi-pack P80 4.0% / 15.0% margin) and rings/enhancers (Single P50 10.6% / 12.3% margin vs Multi-pack P50 7.3% / 16.7% margin). Boundary exception: Do NOT force multi-packs on low-ticket nose/belly rings already under ~$11 (where single-item return is only 3.0% and bundling pushes price toward the return-friction threshold).
T5 高期待材质验证 (Expectation-Gap Materials — Moissanite / 925 Silver): Moissanite P50 8.1% (P80 11.5%) vs stainless steel 4.2%, driven by diamond-tester/carat-size expectations rather than breakage (only 26.5% unsellable; 73.5% resalable). Require ear-scale photos and clear spec/certificate copy.
T6 卫生/拆封全损 (Unsellable-on-Open Loss Multiplier): Nose rings (64.8% unsellable), belly rings (67.1%), ear cuffs/clips (56.1%), and bridal sets (79.5%) turn each return into 2.5x–3x the loss of moissanite (23.0%). Mandate transparent see-through tamper-evident packaging so buyers inspect size/color before breaking the seal.

Tag-Stacking Return-Loss & Approval Gate (Count of T1–T5):

0–1 Tags (Safe Zone, P50 3.7% / P80 6.3%–6.8%): Reserve 4.5% return loss in P&L; ops red line at 6.5%–7%.
2 Tags (Caution Zone, P50 7.8% / P80 10.7%): Reserve 9.0% return loss in P&L; ops red line at 11%; require explicit packaging/sizing mitigation before launch.
>= 3 Tags (High-Risk Zone, P50 11.5% / P80 14.9%): Reserve 12.0%+ return loss in P&L; allow ONLY if stress-tested Net Margin >= 15% AND product is NOT a T6 high-unsellable hygiene item—otherwise Red-Light Reject.

5. Enforce Variation Matrix & Unit Economics Stress Test

Check variation discipline and run a transparent landed-cost P&L calculation in USD (convert RMB COGS at 7.2 unless specified otherwise):

Variation Discipline: Multi-pack/set listings stay at 1 to 4 variants (fast 20 to 50 day turnover); base material/chain listings stay at 8 to 25 variants; sized ring exceptions must never exceed 25 core SKUs on first batch (never launch 45 to 60 SKUs upfront).
Unit Economics Formula: Calculate Net Profit = Selling Price - Referral Fee (15%) - FBA Fee ($3.30 to $3.80 for light jewelry) - Landed COGS (full material + labor for precious metals + ~$0.40 to $0.70 freight & packaging) - Ad Cost (stress-test at 15% TACOS) - Return Loss (Tag/Category Return Rate x (FBA fee + Category Unsellable % x Landed COGS)). Use real category unsellable % (e.g., ~23% moissanite, ~28%–38% rings/flat-back, ~56%–67% ear-cuffs/nose/belly, ~80% bridal sets) rather than a flat 50% guess.
Pass Thresholds: Target Net Margin >= 18% (Track 1/3 >= 22%), Price-Tiered CVR target (>= 12% for $10 to $15 Track 2; >= 5% for $20 to $30 Track 1/3), Natural Order Share target >= 53%, and 6-month cumulative profit potential >= $15,000 per parent ASIN.

6. Deliver Go / Conditional Go / Kill Verdict

Present a concise executive scorecard for each candidate covering:

Track assignment, Kill List 1.0 result, and T1–T6 Return-Risk Tag Score (0–1 Safe / 2 Caution / >=3 High-Risk + T6 unsellable flag).
Live US market demand, price band, and competitive gap.
Unit economics table (COGS, target price, stress-tested net margin at 15% TACOS, tag-adjusted return rate, and category unsellable %).
Exact launch specification if approved: recommended pack count, SKU/size cap, visual/packaging differentiation hook, and 45-day circuit-breaker KPIs.

Gotchas

Never apply the 12% CVR rule blindly to $20 to $30 high-ticket or smart-ring ecosystem products; always evaluate CVR jointly with CPC, ACOS, and dollar profit per unit.
Never apply a flat 15% return rate or flat 50% unsellable assumption across categories; always use the T1–T6 tag-stacking model and category unsellable %.
Never approve a 2-pack or 3-pack silver/titanium ring set without checking whether COGS forces the selling price above the market's willingness to pay (especially when RMB 40 to 50 COGS eats into $19.99 to $24.99 margin).
Never launch full size runs (Size 5 to 14 across multiple colors = 40 to 60 SKUs) on batch 1; validate core sizes (women 6 to 9, men 8 to 11) first to avoid dead tail stock.
Never expose internal API keys or credentials in reports or chat.
===== END =====

===== SKILL: dingfeng-dev-radar =====
[Source: Turn 127 | Truncated: No (verified expanded in Step 272)]

dingfeng-dev-radar
Discover, benchmark, and generate high-win-rate Amazon US product opportunities using Yashengweige's 8 core development iron laws upgraded with AI combinatorial discovery, 50/50 dual-radar scanning, and Dingfeng's dynamic return-risk gates. Use whenever the user asks to run daily or periodic product opportunity discovery, scan Yashengweige or benchmark competitor stores, reverse-engineer benchmark seller strategies, apply the 15-axis innovation checklist (bulk, size, audience, scenario, theme, material, with/kit/set/and combos), mine high multi-unit purchase rate (多购率) opportunities, or build a product development discovery sheet (开发探测表).

Instructions

dingfeng-dev-radar

Front-end Amazon US product opportunity discovery and benchmark-validation engine. Inherits Yashengweige's (亚声威格) 8 proven medium-to-long-tail development iron laws and upgrades them with AI combinatorial scanning, 50/50 dual-radar sourcing, and pre-launch T1-T6 return-risk filtering so Dingfeng and Yajie can outperform traditional human-driven catalog teams.

When to Use

Running daily or weekly opportunity discovery (target: screen 100 candidates down to high-conviction Go/Test pitches).
Scanning Yashengweige's 25 jewelry brands or broader benchmark brands to reverse-engineer what actually works right now rather than blindly copying.
Generating differentiated product concepts from the 15-axis innovation checklist and ABA-weighted dictionaries (audience, disease/pain, scenario, function, theme, color palette, size, material).
Mining internal high multi-unit purchase rate (多购率 >= 10%) SKUs and low-AO (< 0.1) competitor niches for upward pack-count or size-extension launches.
Producing a standardized Development Discovery & Benchmark Comparison Sheet (开发探测表) that hands off cleanly to dingfeng-jewelry-selection-v2.

Core Methodology: Yashengweige's 8 Iron Laws (Inherited)

Apply these 8 validated laws during every discovery cycle:

1. Core Growth Formula (开发方法 x 使用强度 = 业绩爆发): Pick one proven demand model (bulk multi-pack, size extension, audience/scenario migration, or theme/color transplant) and scale its usage intensity across large-capacity markets first. Always verify total market capacity before celebrating differentiation, because tiny niches cannot carry launch and operating overhead.
2. Medium-to-Long-Tail Is Unmet Certainty, Not Failed Blockbusters: Do not fight factories and brand sellers head-on in saturated mainstream specs (win rate < 20%). Target clearly underserved mid-tail pockets (such as a 2L pink insulated tumbler instead of another 500ml cup) where demand is explicit, competition is thin, and win rate reaches 70%+.
3. Table-Driven Combinatorial Innovation (15-Axis Checklist): Treat innovation as structured table math rather than intuition. Combine high-volume axes from the 15-dimension checklist (market segment, pack count, color/palette, size, shape, graphic/theme, function, material, combo/split, packaging, price tier, quality, sales/listing, AI ideation, root demand) sorted by ABA search volume to expose low-competition pockets invisible to casual browsing.
4. Three Universal Demand Engines (Count, Size, Audience/Scenario):
   - Count (Bulk & 2-to-N): Watch multi-unit purchase rate (多购率 >= 10% tests higher pack count; >= 20% mandates larger pack). Scan Hot New listings with pack >= 2 to spot unsaturated quantity ladders. For lower-aesthetic or functional lines, prioritize single-color + single-size + multi-pack over risky mixed-color assortments.
   - Safe Combos: Trust only ABA-validated combo structures: with / kit / set (primary item + accessory) and and (proven co-demand pairs). Never invent random bundles.
   - Size: Assume every human-worn or external-use product has imperfect default sizing. Systematically probe large / small / mini / plus size / long / extra wide modifiers on core keywords.
5. Low-Competition Quantitative Signals: Prioritize niches showing AO < 0.1 (low competitor ad-keyword ratio vs organic keywords), non-variation new releases selling well with < 10-20 reviews, historical super-cycle mirrors (Halloween, Christmas, Summer, Winter), and off-Amazon validation via US Google Image natural rankings and Amazon Customers also search.
6. Market-Based Pricing (Anti-Margin-Destruction): Price by market value, never cost-plus alone. When pioneering a larger pack (for example, 100 pcs when peers top out at 50 pcs), price attractively vs buying 2 x 50 pcs while keeping 40%-50%+ gross margin (hard floor >= 30%). Never undercut internal company listings with destructive low-price competition.
7. 4.2-Star Survival Floor: Never sacrifice baseline quality to hit a bulk price point. Products below 4.0-4.2 stars steadily lose organic and ad placement eligibility.
8. 3D Spatial Visual Hierarchy: Main images and surface patterns must show depth, proportion, lighting shadow, and real-world scale rather than flat graphic layouts.

Transcendence Layer: 5 Upgrades to Beat Yashengweige

Overlay these 5 AI-native advantages on every candidate before recommending launch:

1. Pre-Launch Return & Unsellable Veto (Anti-Overstock): Filter every candidate immediately through Yajie's dynamic sub-category return benchmarks and T1-T6 high-return tags (T1 occasion, T2 price >= $20 inflection, T3 hard size, T4 single-item vs multi-pack, T5 expectation-gap material, T6 hygiene unsellable > 55%). Reject apparent blue oceans that hide 12%+ returns or 65%+ unsellable loss without a physical packaging fix.
2. Jewelry Bulk Boundary Rule: Apply multi-pack expansion aggressively in flat-back piercing and stacking/regular rings (proven to lower returns and lift net margin by 4.4-5.8pp), but do NOT force bulk packs onto sub-$11 nose or belly rings where single units already sit below the return-friction line and bundling pushes price into higher return sensitivity.
3. Hardware Ecosystem + Aesthetic Premium Moat: Pair Yashengweige's mid-tail engine (Track 2 base) with Track 1 smart-wearable ecosystem accessories (Oura/smart-ring stacking bands, 22%+ net margin) and founder-curated aesthetic differentiation in the $15-$30 tier where mass-catalog competitors are structurally weak.
4. 50/50 Dual-Radar Sourcing: Split discovery bandwidth 50% on Giant Validation Radar (live scanning Yashengweige's 25 jewelry brands plus cross-category iron-law exemplars to decode active winning mechanics) and 50% on Leading Signal Radar (internal high-multi-buy SKUs, new hardware launches, social/TikTok micro-trends, and rising ABA search terms).
5. Closed-Loop Ops Data Bus: Pull weekly ops feedback (child-ASIN return spikes, 1-3 star VOC pain points, exact Top-of-Search CTR < 5% friction, and 45-day $1,500 launch circuit-breaker postmortems) directly into next week's redesign and product-line extension queue.

Workflow Steps

1. Run 50/50 Dual-Radar Scan

Giant Validation (50%): Query SellerSprite MCP across Yashengweige's 25 jewelry brands (SATINIOR, Hicarer, Yaomiao, Batiyeer, Ecally, Inbagi, Glenmal, Quelay, Henoyso, Haysandy, taiyin, Aurelema, Sureio, MTLEE, Fumete, Huquary, Highergo, Kigeli, Junkin, Juexica, Jadive, Lenwen, JenPen, mudder, Bonuci). If jewelry sample volume is sparse, simultaneously pull high-velocity cross-category Yashengweige exemplars (from their core brands) that demonstrate Bulk, Size, Audience/Scenario, Theme, or with/kit/set/and combos, and map each mechanic into US jewelry.
Leading Signals (50%): Combine internal Sellfox high-velocity/high-return-pain SKUs, SellerSprite low-review Hot New (reviews < 30, monthly sales >= 300, pack >= 2), and 15-axis combinatorial prompts.

2. Decode Iron-Law Mechanics & Tag Risks

For each benchmark ASIN or candidate, record:

Matched Iron Law: Which of the 8 laws drives its sales (Bulk Ladder, Size Extension, Audience/Scenario Migration, Theme/Color Palette, with/kit/set/and Combo, Low-AO Pocket, etc.).
Transcendence Angle: How Dingfeng/Yajie beats it (Track 1 hardware ecosystem, material/pain-point upgrade, aesthetic/3D visual upgrade, tamper-evident packaging, or better pack-count tier).
Pre-Filter Tags: Assign Track (1/2/3), T1-T6 return tags, expected return tier, and Kill List 1.0 check.

3. Deliver Development Discovery Sheet (开发探测表) & Handoff

Output a structured Excel workbook (following system:excel-processing) or concise decision table containing:

Sheet 1: 亚声威格饰品实盘对照 (live brand/ASIN metrics, matched iron law, weaknesses we can beat).
Sheet 2: 亚声威格跨类目铁律标杆与饰品迁移映射 (non-jewelry exemplars decoded into concrete jewelry innovation directions).
Sheet 3: 鼎丰/亚杰饰品高胜率机会探测池 (ranked candidate opportunities with Track, T1-T6 risk score, target price/pack, differentiation hook, and Go/Deep-Dive/Kill recommendation).

Hand off approved Deep-Dive candidates directly into dingfeng-jewelry-selection-v2 for full factory COGS and unit-economics verification.

Gotchas

Never copy a Yashengweige ASIN verbatim; always extract the underlying demand mechanic and upgrade material, aesthetics, packaging, or return-control structure.
Never extrapolate a bulk-pack rule blindly into sub-$11 hygiene piercing items without checking T4/T6 unsellable loss.
Never mix Dingfeng and Lingxi internal store reports when pulling internal leading signals; tag company ownership cleanly on shared statistical benchmarks only.
Never expose internal API keys or credentials in scripts, workbooks, or chat.
===== END =====

===== TABLES: 《六类信息输入标准与五步复利闭环 v2.0》(Turn 90 & Turn 91) =====
[Source: Turn 90 & Turn 91 | Truncated: No]

--- Turn 90 原文（六类信息规范完整字段 + 配套五步复利闭环表格） ---
以下为鼎丰亚马逊 AI 中台《六类信息规范》中定义的完整标准（含口径去重原则、六类信息源字段与人机边界、配套五步复利闭环，以及 v2.0 总纲补充的扩展指标）。
口径去重原则：竞争环境管对手货盘，搜索与流量管需求盘子与我方站位，经营结果管财务与供给硬约束；每类信息直连曝光、点击率、转化率动作，并要求 14 天回写验证形成复利。
六类信息源字段规范与动作路由
1. 商品事实
标准字段（去重单口径）：父/子 ASIN、件数/对数、真实材质与牌号、尺寸/规格、标价与券/划线价、星级与评分量、面向客户人群与用途
数据来源与抓取方式：店铺后台商品表、供应链材质凭证、亚马逊前台详情页（API/采集）
更新频率：上新/改版必核；每周自动巡检
主要指向动作：曝光（防属性错词）、转化率（防预期差）
AI 主导边界：自动比对标题/五点/变体图与实物口径是否冲突，标记多变体共用文案风险
人工决策边界：确认实物工艺、材质凭证、真实卖点与适用人群边界
缺数 / 异常触发规则：标题/五点/副图任一规格冲突或评分 < 4.2，立即标红并禁扩量
2. 用户需求
标准字段（去重单口径）：买点、卖点、痛点、痒点、爽点；本品 1–3 星差评归因、退货原因分布、VOC 买家之声、竞品高赞场景与社媒反馈
数据来源与抓取方式：卖家后台 VOC/退货报告、本品及竞品评论原文、海外社媒真实评论、优秀 Listing 卖点
更新频率：每周（退货/VOC）；大改图前专项深挖
主要指向动作：点击率（提炼首屏卖点）、转化率（副图/改品）
AI 主导边界：按子体聚类 1–3 星差评与退货原因，输出痛点占比与竞品好评爽点对照
人工决策边界：判断痛点属于“改图能解的认知差”还是“必须找工厂改的品控硬伤”
缺数 / 异常触发规则：30 天退货件数异常或差评原文缺失，禁止直接改图或加预算
3. 竞争环境
标准字段（去重单口径）：核心词首页直接竞品 vs 低价替代款；整套价与同材质每件/对单价、评价量与品牌壁垒、对手流量词强度、款式新颖度
数据来源与抓取方式：美国站核心词首页快照、卖家精灵单 ASIN 词表与页面评分（LQS）
更新频率：每周核心词快照；竞品异动即时复核
主要指向动作：点击率（首图区分度）、转化率（定价与锚点）
AI 主导边界：自动抓首页快照，按材质/件数/用途分组计算同材质单价并标出低价替代锚点
人工决策边界：判断买家为何选便宜畅销款、我方有无理由不跟价，以及审美差异取舍
缺数 / 异常触发规则：同页直接竞品降价/断货或新爆款进前 5，触发竞品复核卡
4. 搜索与流量
标准字段（去重单口径）：核心词月搜索量与趋势、单 ASIN 反查流量词/自然词数、自然观测位与首页快照位、广告位分布（顶部/其余/详情页）、ABA 点击与转化份额
数据来源与抓取方式：亚马逊 ABA 周报、赛狐广告位/搜索词日报、卖家精灵反查词表
更新频率：周报（ABA/词表）；广告位与搜索词周二/五
主要指向动作：曝光（拓词/卡位/否词）、点击率（分版位诊断）
AI 主导边界：监控流量词缺口、自然位异动、分版位 CTR/CPA，以及 7/14/30 天否词候选
人工决策边界：决定核心词卡位优先级、泛词是否保留，以及跨词族否词放行
缺数 / 异常触发规则：ABA 点击份额领先但转化份额落后直接竞品 > 2pp，强制路由至页面转化排查
v2.0 总纲扩展指标：将精准活动搜索结果顶部（Top of Search）广告位点击率作为判断链接真实点击竞争力的核心判据，异常时直接触发主图/标题优化动作卡
5. 页面与购买
标准字段（去重单口径）：手机端首屏标题可读性（件数/核心规格是否被截断）、主图差异化与间距、副图逻辑顺序、变体切换对应度、Sessions 与订单/Session CVR
数据来源与抓取方式：后台业务报告（Sessions/CVR）、手机端前台截图、主副图逐张核验
更新频率：每周（CVR）；每次图文改版前后 14 天对照
主要指向动作：点击率（主图/标题）、转化率（副图/视频/变体）
AI 主导边界：对照同页 Top 竞品逐张检查主副图信息缺口（尺寸标尺、配件清单、佩戴效果）
人工决策边界：审美取舍、决定首图与前 3 张副图表达顺序及单变量 A/B 测试方案
缺数 / 异常触发规则：单次改图/改标题只动一个变量，同步冻结价格/券/主词出价对照 14 天
6. 经营结果
标准字段（去重单口径）：标价模拟广告前毛利、赛狐发货口径广告后净利率、广告费率与本品口径 ACOS/CPA、退货退款率、按近 7 天日销算 FBA 可售天数、在途交期与现金占款
数据来源与抓取方式：财务毛利表（01US/02US）、赛狐利润与广告日报、FBA 库存与供应链排期表
更新频率：周一/周四（库存）；每周（利润/广告闸门）
主要指向动作：全动作生死闸门（决定能否放量/降价/清仓）
AI 主导边界：自动按本品归因重算 ACOS/CPA、按近 7 天流速预警断货、校验 CPA 是否击穿毛利
人工决策边界：设定各链接任务标签（爆款冲量/差异化利润/清仓），审批跨品/断货期例外
缺数 / 异常触发规则：CPA > 广告前毛利 或 近 7 天可售天数 < 补货交期，中台硬性拦截加预算
配套：五步复利闭环与动作卡回写规范
闭环阶段	动作定义与必填交付物	完成标准	AI 提效杠杆 vs 人工把关点	常见陷阱与复利沉淀
1. 选择课题	挑出最值钱的单一瓶颈并绑定任务标签（爆款/利润/清仓）；必填课题定义、异常指标与原表坐标、产品任务标签	明确“只解一个核心矛盾”，不混谈多问题	AI 扫描全盘异常按利润影响排序；人判断是否值得投入运营/供应链精力	防拿旧基准全线报警、抓芝麻丢西瓜；沉淀高价值课题类型清单
2. 升级信息源	按六类规范只补该课题缺失的关键证据；必填已核实证据、原表坐标、缺口信息源清单	区分单次快照、购买角标、第三方估算、ABA 与后台账	AI 通过赛狐 API、卖家精灵 MCP 自动拉齐；人识别口径冲突并补线下品控/差评原文	防跨品订单当本品、广告前毛利当净利；高频缺口固化进自动抓取字段
3. 写作验证	写清判断逻辑、单变量动作、前置闸门与 14 天预测值；必填单变量动作、前置闸门、14 天定量预测目标	预测必须可证伪（如 ABA 转化份额从 8.2%→10%+）	AI 生成结构化动作卡并校验三道闸门；人拍板优先级、否决自相矛盾动作	防只写“优化主图/控 ACOS”无定量目标；形成“假设→动作”决策档案
4. 工具反馈	执行后第 7/14 天自动回写结果并打错因标签；必填实际执行日期、14 天后真实值、错因分类	错因必选其一：缺数据 / 逻辑错 / 未执行 / 外部突变	AI 到期自动拉取赛狐/ABA 回填并高亮偏差；人复核是否执行走样或受外部干扰	防只写“待执行”无回写断链；按月统计动作卡有效率并迭代闸门参数
5. 复利体系	多链接与反例验证有效的经验升级为规则/SOP；必填规则逻辑、适用任务标签、明确失效场景	至少 2 个不同链接正例 + 1 个反例边界验证	AI 将通过规则写入预警与路由引擎；人决定全公司推广还是仅限特例	防把单品偶然成功当规律盲目放大上新；模型升级时知识库直接提升命中率

--- Turn 91 原文（Six-Information-Sources Input Standard v2.0 汇总表 + Five-Step Compounding Loop） ---
已将《六类信息输入标准与五步复利闭环（v2.0）》同步写入运营分析 Skill（dingfeng-amazon-ops-review）并归档至云端。
云端标准文档：鼎丰AI中台-六类信息输入标准与五步复利闭环-v2.0（已存放在 01_核心方法论与原始模板）
本次更新同步落地的核心内容：
六类信息输入标准 v2.0：完整内置口径去重原则、六大模块字段定义、数据源与更新频率、AI 主导 vs 人工决策边界，以及异常触发规则。
v2.0 新增硬规则：在「搜索与流量」纳入精准活动搜索结果顶部（Top of Search）CTR 作为主图/标题重构触发器；在「经营结果」纳入多变体子体退货钻取与新品 45 天 $1,500 广告硬熔断机制。
五步复利闭环与三道闸门：固化「选择课题 → 升级信息源 → 写作验证 → 工具反馈（14 天强制回写错因）→ 复利体系」闭环，并在每次调用运营复盘 Skill 生成控制塔工作簿时自动保留 六类信息规范 参考页。

Six-Information-Sources Input Standard (六类信息输入标准 v2.0)
Deduplication Principle (口径去重原则):
- 竞争环境 owns competitor assortment & pricing anchors;
- 搜索与流量 owns demand pool, our ranking position, & placement-level ad traffic;
- 经营结果 owns financial & supply hard constraints.
Every information source routes directly to Exposure (曝光) / CTR (点击率) / CVR (转化率) single-variable actions and requires 14-day write-back verification.

模块	标准字段（去重单口径）	数据来源与频率	主要指向动作	AI 主导边界 vs 人工决策边界	缺数 / 异常触发规则
1. 商品事实	父/子ASIN、件数/对数、真实材质与牌号、尺寸/规格、标价与券/划线价、星级与评分量、面向客户人群与用途	店铺后台商品表、供应链材质凭证、亚马逊前台详情页（上新/改版必核；每周自动巡检）	曝光（防属性错词）、转化率（防预期差）	AI：自动比对标题/五点/变体图与实物口径冲突，标记多变体共用文案风险；人：确认实物工艺、材质凭证、真实卖点与适用人群边界	标题/五点/副图任一规格冲突或评分 < 4.2，立即标红并禁扩量
2. 用户需求	买点、卖点、痛点、痒点、爽点；本品1–3星差评归因、退货原因分布、VOC买家之声、竞品高赞场景与社媒反馈	卖家后台VOC/退货报告、本品及竞品评论原文、海外社媒真实评论、优秀Listing卖点（每周退货/VOC；大改图前专项深挖）	点击率（提炼首屏卖点）、转化率（副图/改品）	AI：按子体聚类1–3星差评与退货原因，输出痛点占比与竞品好评爽点对照；人：判断痛点属于“改图能解的认知差”还是“必须找工厂改的品控硬伤”	30天退货件数异常或差评原文缺失，禁止直接改图或加预算
3. 竞争环境	核心词首页直接竞品 vs 低价替代款；整套价与同材质每件/对单价、评价量与品牌壁垒、对手流量词强度、款式新颖度	美国站核心词首页快照、卖家精灵单ASIN词表与页面评分（LQS）（每周核心词快照；竞品异动即时复核）	点击率（首图区分度）、转化率（定价与锚点）	AI：自动抓首页快照，按材质/件数/用途分组计算同材质单价并标出低价替代锚点；人：判断买家为何选便宜畅销款、我方有无理由不跟价及审美取舍	同页直接竞品降价/断货或新爆款进前5，触发竞品复核卡
4. 搜索与流量	核心词月搜索量与趋势、单ASIN反查流量词/自然词数、自然观测位与首页快照位、广告位分布（顶部/其余/详情页）、精准活动搜索结果顶部（Top of Search）CTR、ABA点击与转化份额	亚马逊ABA周报、赛狐广告位/搜索词日报、卖家精灵反查词表（周报ABA/词表；广告位与搜索词周二/五）	曝光（拓词/卡位/否词）、点击率（分版位诊断）	AI：监控流量词缺口、自然位异动、分版位CTR/CPA与7/14/30天否词候选；人：决定核心词卡位优先级、泛词保留与跨词族否词放行	ABA点击份额领先但转化份额落后直接竞品 > 2pp，强制路由至页面转化排查；精准活动Top of Search CTR 显著低于同词类目均值时，直接触发主图/标题重构动作卡
5. 页面与购买	手机端首屏标题可读性（件数/核心规格是否被截断）、主图差异化与间距、副图逻辑顺序、变体切换对应度、Sessions与订单/Session CVR	后台业务报告（Sessions/CVR）、手机端前台截图、主副图逐张核验（每周CVR；改版前后14天对照）	点击率（主图/标题）、转化率（副图/视频/变体）	AI：对照同页Top竞品逐张检查主副图信息缺口（尺寸标尺、配件清单、佩戴效果）；人：审美取舍、决定首图与前3张副图表达顺序及单变量A/B测试方案	单次改图/改标题只动一个变量，同步冻结价格/券/主词出价对照14天
6. 经营结果	标价模拟广告前毛利、赛狐发货口径广告后净利率、广告费率与本品口径ACOS/CPA、退货退款率（含多变体子体退货钻取）、按近7天日销算FBA可售天数、在途交期与现金占款	财务毛利表（01US/02US）、赛狐利润与广告日报、FBA库存与供应链排期表（周一/周四库存；每周利润/广告闸门）	全动作生死闸门（决定放量/降价/清仓/新品熔断）	AI：按本品归因重算ACOS/CPA、按近7天流速预警断货、校验CPA是否击穿毛利与新品45天熔断线；人：设定链接任务标签（爆款冲量/差异化利润/清仓），审批跨品/断货期例外	CPA > 广告前毛利 或 近7天可售天数 < 补货交期 硬性拦截加预算；新品上架满45天且累计广告消耗达 $1,500 仍满足自然单 < 35% 或 CVR 不达标，触发硬熔断清仓

Five-Step Compounding Loop (五步复利闭环与动作卡回写规范)
- 选择课题：从异常指标中挑出最值钱的单一瓶颈并绑定产品任务标签（爆款/利润/清仓），明确“只解一个核心矛盾”。
- 升级信息源：按六类规范只补该课题缺失的关键证据，严格区分单次快照、购买角标、第三方估算、ABA 与后台账，杜绝把跨品订单当本品、把广告前毛利当净利。
- 写作验证：落笔写清判断逻辑、单变量动作、前置闸门与 14 天可证伪定量预测值（如 ABA 转化份额从 8.2% → 10%+），拒绝模糊的“优化主图/控 ACOS”。
- 工具反馈：执行后第 7/14 天拉取赛狐/ABA 真实值回写结果，并强制标注错因分类（必选其一：缺数据 / 逻辑错 / 未执行 / 外部突变）。
- 复利体系：经至少 2 个不同链接正例 + 1 个反例边界验证有效的经验，升级为中台自动预警规则或 SOP（如写入 Kill List 或路由引擎）。
===== END =====

===== METHODOLOGY: 亚声威格 8 条开发铁律 + 5 个结构性盲区 (Turn 125) =====
[Source: Turn 125 | Truncated: No]

三份文件已全部读完并拆解完毕：
《2022–2024 年业务信息整理》：周董与开发高层的核心战法原话（中长尾逻辑、大容量细分、Bulk 多数量、尺寸探寻、Google 站外搬迁、历史镜像、定价哲学）。
《创新方向 checklist 1.1》：一套 16 个工作表的结构化组合创新词典（15 大创新轴 + 678 个人群/疾病词、209 个场景词、799 个功能词、1,565 个主题词、327 个主题色系、318 个材质工艺词、66 个尺寸词、117 个外观形状词，全部带 ABA 销量权重）。
《店铺品牌名.xlsx》：共 432 个亚声威格去重品牌，其中已标出 25 个饰品活跃店铺（SATINIOR、Hicarer、Yaomiao、Batiyeer、Ecally、Inbagi、Glenmal、Quelay、Henoyso、Haysandy、taiyin、Aurelema、Sureio、MTLEE、Fumete、Huquary、Highergo、Kigeli、Junkin、Juexica、Jadive、Lenwen、JenPen、mudder、Bonuci）。
站在巨人肩膀上要超越他，必须先拆透他凭什么赢，再精准打击他时代的局限性。

一、反向沉淀：亚声威格的 8 条底层开发铁律（直接继承）
1. 核心增长母公式：开发方法 × 使用强度 = 业绩爆发
业绩拉开差距不是因为勤奋，而是选对一个确定性需求模型后，在大容量市场里把使用强度打满（“先看容量，再看差异化”——小众市场做再精也养不起上架和运营成本，大容量市场的细分才值钱）。
2. 中长尾 ≠ 失败的爆款，而是「低竞争确定性需求」
工厂和精品卖家死磕 350–500ml 保温杯（胜率 <20%），亚声威格专打“2L 粉色保温杯”这类明确但供给空白的细分（胜率做到 70%+）。
3. 把创新从“玄学”变成“表格组合工程”
“一眼看到的不是细分，做表格做需求组合排序才是。”把产品拆成 15 个创新维度，用带销量权重的人群/场景/功能/主题/尺寸/色系词典做交叉穷举，优先打高销量维度的低竞争组合。
4. 三大普世确定性抓手：数量（Bulk & 多购率）、尺寸、人群/场景迁移
- 数量：紧盯系统多购率（≥10% 试探向上加打包数量，≥20% 必做大包）；用 Hot New 且打包数 ≥2 直接筛 2→N 机会；审美弱的开发优先做“单色+单尺寸+多数量”，严禁乱混色。
- 组合：安全组合只认 ABA 高频词里的 with / kit / set（主件+配件）和 and（8 万+真实强关联刚需），绝不拍脑袋硬拼。
- 尺寸：所有外用产品在尺寸上都默认不完美，任意核心词加 large / small / mini / plus size / long 都是低竞争切口。
5. 低竞争信号雷达（可完全自动化）
- AO 值 < 0.1（广告词数 / 自然词数，对手几乎不投广告）；
- 评论 <10–20 的非变体新品（能自然卖起来必有硬需求）；
- 历史节气镜像（锚定四大超级周期：万圣、圣诞、夏、冬，反查去年同期自然 ABA 词数）；
- 站外搬迁数据锚：用美区 Google 图片自然排序 + 亚马逊前台 Customers also search 做需求佐证，再改款落地。
6. 市场定价法，拒绝恶性成本加成
首创更大打包（如 100pcs）只要比买家买 2 个 50pcs 划算，就敢定 50%+ 毛利，严禁靠海运低成本去打恶性性价比（基础毛利底线 30%+）。
7. 4.2 星长期生存底线
明确预判 4 星以下未来连广告位都会消失，多数量路线绝不能以牺牲基础质量评分为代价。
8. 视觉“立体化、空间化、层次化”
平面感主图与图案必输，必须通过阴影、景深、佩戴与空间参照物呈现真实立体质感。

二、巨人的 5 个结构性盲区（我们「超越他」的 5 个发力点）
亚声威格是 2022–2024 年“千人人力 + 内部选品系统”时代的极致产物，但放在 2026 年的 AI 原生中台与饰品垂类下，他有 5 个天然软肋：
1. 人海背词表 + 铺货滞销 → 我们用「AI 组合穷举 + 事前退货/不可售硬闸门」超越
文档 10-11 自己复盘过：Q2/Q3 铺货加快直接导致 Q4 滞销和大件仓储费暴涨；且当年靠人“背诵人群表、手动填表”。我们可以把他的 12 张词库（4,500+ 词条）灌进 AI，自动做跨维组合，但在探测第一秒就叠加我们刚跑出的「二级品类动态退货基准 + T1–T6 属性标签」，直接枪毙“看似低竞争、实则高退货/高不可售”的假蓝海。
2. 泛类目平价铺货基因 → 我们用「Track 1 硬件生态 + 创始人审美溢价」降维打击
亚声威格靠数量和主题搬迁横扫 $10–$15 平价带，但文档自己也承认团队整体审美偏弱、偏重低门槛微创新。我们在饰品垂类用他的方法稳住 Track 2 基本盘，同时用 Track 1 智能穿戴生态配件（如 Oura 钛戒，高净利 22%+） + 创始人每周 15 分钟高浓度审美拍板，切走 $19.99–$32.99 高溢价段。
3. Bulk 策略一刀切 → 我们用「饰品多购率 + T4/T6 边界条件」精准制导
亚声威格把向上拼数量当通用解，但我们 234 款饰品实盘已证明：平背穿刺和戒指做多件套能降退货并拉高净利 4.4–5.8pp，而 $11 以下鼻钉/肚脐环硬拼大包反而推高退货，且 T6 卫生品不可售高达 65%–79.5%。把“多购率信号”和“T4/T6 约束”绑定，胜率会比他更高。
4. 开发与运营割裂 → 我们用「共享主数据总线 + 45 天硬熔断」形成双向复利
亚声威格体系偏重开发端不断上新，缺运营端向开发端的实时数据反哺。我们的中台把运营端每天跑出的本品归因纯度、精准词顶部 CTR < 5%、子体退货聚类、内部多购率飙升品、45 天 $1,500 熔断复盘直接回写给开发端，做到“老品长出新品、败款沉淀禁区”。
5. 静态 2024 词库 + 人工翻图 → 我们用「50/50 双雷达」提前半拍抢跑
他靠人工搜 Google/TikTok 和去年的历史镜像；我们用 50% 巨人验证雷达（自动抓这 25 个亚声威格饰品店铺的新品与高动销款，反向验证他的最新打法）+ 50% 领先信号雷达（内部高多购率 SKU、硬件新品发布、社媒爆梗与 ABA 上升词），既不抄作业也不慢半拍。

三、沉淀出的「超越版」开发前段规则（可直接固化为新技能）
把以上全部融合成一套 4 步开发探测与立项引擎，补齐你开发端前段的技能空缺：
- 机会探测层（日筛 100 候选）：50% 来自亚声威格 25 个饰品店 + 行业低 AO (<0.1) / 少评非变体新品 / Hot New >= 2 pack 扫描；50% 来自内部多购率 ≥10% 线索 + 12 张创新词库（人群/场景/尺寸/主题/色系）AI 自动交叉 + 站外 Google 图片/社媒热词。
- 方案生成层（只做高胜率组合）：强校验“大容量优先 + 单一核心差异化”；组合只允许 with/kit/set/and 实证刚需；平背穿刺/戒指优先多件套，$11 以下低退单款不硬拼；严禁内部同线恶性低价内卷。
- 硬闸门过滤层（接入已有 dingfeng-jewelry-selection-v2）：依次过 3 赛道路由 → Kill List 1.0 → T1–T6 高退货属性叠加打分 → 真实类目不可售利润测算（毛利 ≥30%、净利 ≥18% / Track 1 ≥22%）→ 4.2 星品控防线。
- 审美与交接层：输出高浓度 1 页纸决策卡（附首图立体化/空间化视觉脚本 + 工厂采购防呆条款 + 45 天 $1,500 熔断线），创始人只需每天 15 分钟做 Go/Kill 拍板。
===== END =====