---
name: six-info-ops-diagnostic
description: "Acquire, validate, and diagnose Amazon listings using the Six-Information-Sources Standard v2.0 (六类信息输入标准 v2.0) and Five-Step Compounding Loop. Use whenever the user asks to collect or audit the six information sources, run a listing diagnostic, check ad attribution purity, analyze placement-level CTR/ACOS arbitrage, audit multi-variant copy or dynamic sub-category returns and high-return risk tags, calculate real procurement margin (including precious metals and EU VAT), generate single-variable operational action cards, or perform Amazon operations troubleshooting for Dingfeng (鼎丰) or Lingxi (灵犀) across US and EU marketplaces."
---

# six-info-ops-diagnostic

> **Antigravity 工作区数据底座绑定（相对路径 · 跨机便携版）**
> - 中台根目录：当前工作区根（参见 `AGENTS.md`、总纲脑图 `mindmap/`、全景文档 `docs/云盘原表全景整合字典.md`、结构化数据 `data/`、云盘原表 `data/drive/`）。
> - 总纲唯一真相源：`mindmap/鼎丰AI中台-开发运营总纲思维导图-v2.md`（修改后运行 `python mindmap/build_mindmap.py` 重建 HTML）。
> - MCP 服务严格按主体物理隔离调用：`sellfox-dingfeng`（仅鼎丰 7 店）、`sellfox-lingxi`（仅灵犀四店及亚杰基准，严禁与鼎丰混查）、`sellersprite`、`yishu-zhongtai`（贵金属必取含料全价）。密钥仅存于本机 `~/.gemini/config/mcp_config.json`。

> **本技能工作区基线路径（按主体硬隔离读取）**：
> - 共享退货基准（246 父体 19 类目 + 动态闸门映射 CSV）：`data/benchmarks/退货率与经营约束基准表_v1.0/`
> - 鼎丰专属基线与毛利 CSV：`data/dingfeng_exclusive/全13款赛狐实时回填与执行清单_20261208/`
> - 灵犀专属基线（四店 56 款 v2.0 + 美站 L/S 毛利 + 欧站 WMM/SZQ 毛利 CSV）：`data/lingxi_exclusive/`（欧站新人合规速查：`docs/灵犀-欧洲站运营新人速查卡片-21UK-21EU.md`；飞书只读拉取：`python tools/feishu_bitable.py`）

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

Evaluate every listing against three hard gates before issuing growth actions:

- Profit Gate: Compare CPA vs Simulated Pre-Ad Gross Margin. If CPA > Pre-Ad Margin (negative ad unit economics) or Advertised-ASIN Order Share < 50%, block scaling and route to P0 Profit Bleed Control.
- Inventory Gate: Compare 7-day velocity FBA sellable days vs restock lead time. If sellable days < lead time (or hero child SKU is near stockout), block scaling and route to P0 Stockout Defense (cut broad/auto budget 30%-50% to protect organic rank while expediting restock). Also flag > 120d overstock red light on aging SKUs.
- Quality & Dynamic Return Gate (Replace One-Size-Fits-All 15% Red Line):
- Sub-Category Dynamic Red Line (calibrated on 246 US parent ASINs / 1.03M units, weighted avg 5.4%; Yellow = P50 x 1.3, Red = MAX(P80, P50 + 3pp)):
- Low-Return Tier: Piercing tools (5.1%), Basic studs (6.0%), Nose/Septum (6.2%), Belly rings (6.3%), Hoops (6.4%), Flat-back/Cartilage (6.7%).
- Mid-Return Tier: Bracelets/Anklets (7.4%), Clip-on/Magnetic (8.7%), Pendant necklaces (10.8%).
- High-Return Tier: Ring enhancers (11.7%), Moissanite studs (12.5%), Regular/Wedding rings (13.4%), Cuban/Basic chains (14.1%), Bridal/Party sets (15.8%).
- 6 High-Return Attribute Tags (T1–T6) & Tag-Stacking Diagnostic:
- Tag each listing for T1 强场景/脉冲 (P50 11.5%), T2 高客单价 >= $20 (P50 10.9% inflection), T3 强尺码敏感 (P50 8.5%), T4 单款孤品 (higher return than multi-pack in flat-back & rings; exception: sub-$11 nose/belly singles), T5 高期待材质验证 (Moissanite 8.1% / 925 silver 4.7%), and T6 卫生/拆封全损 (unsellable 56%–79.5%).
- Tag-Stacking Red Line (Count of T1–T5) when sub-category sample is small: 0–1 tags alert at > 6.5%–7%; 2 tags alert at > 11%; >= 3 tags alert at > 14%–15%.
- T6 Unsellable-Loss Audit: Even if headline return rate is below red line, flag packaging/QC action whenever unsellable return share > 55% (e.g., nose/belly/ear-cuff/bridal) and prioritize transparent see-through tamper-evident packaging.
- If 30-day return rate breaches the dynamic sub-category/tag red line OR star rating < 4.2, route to P0 VOC / Quality Repair (drilling down to offending child ASINs first).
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
