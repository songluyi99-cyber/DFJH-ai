---
name: dingfeng-jewelry-selection-v2
description: "Evaluate and audit Amazon US jewelry product development proposals using the Dingfeng and Lingxi Jewelry High-Win-Rate Sniping 2.1 methodology. Use whenever the user asks to evaluate a new jewelry product idea, test a product against the Kill List, audit a selection proposal, calculate jewelry unit economics and break-even TACOS, check variation matrix discipline, score high-return attribute tags, or run a go/no-go decision on earrings, rings, necklaces, bracelets, body piercing jewelry, or smart-ring accessories."
---

# dingfeng-jewelry-selection-v2

> **Antigravity 本地化与数据底座绑定（迁移自 Gemini 网页版 + Google Drive，2026-12-11）**
> - 中台根目录：`G:\dingfeng-ai-zhongtai`（总纲脑图 `mindmap/`、全景文档 `docs/云盘原表全景整合字典.md`、结构化数据 `data/`、云盘原表 `data/drive/`）。
> - 总纲唯一真相源：`G:\dingfeng-ai-zhongtai\mindmap\鼎丰AI中台-开发运营总纲思维导图-v2.md`（42 节点，修改后运行 `python G:\dingfeng-ai-zhongtai\mindmap\build_mindmap.py` 重建 HTML）。
> - 已配置全局 MCP 服务（严格按主体物理隔离调用）：
>   - `sellfox-dingfeng`：鼎丰专用赛狐 MCP（仅鼎丰 7 店）
>   - `sellfox-lingxi`：灵犀/亚杰赛狐 MCP（灵犀四店及亚杰统计基准，严禁与鼎丰混查混出）
>   - `sellersprite` / `ss_mcp`：卖家精灵 MCP（`ss_mcp` 为新版主力 Streamable HTTP 服务，Python 脚本经 Windows 原生 `curl.exe`/Schannel 严格校验证书调用）
>   - `yishu-zhongtai`：易数中台 MCP（查实采价，贵金属必取含料全价而非工费）
> - 密钥仅存于 `~/.gemini/config/mcp_config.json`，绝不写入技能文件、脚本、工作簿或对话。

> **本技能本地基线路径**：
> - 二级类目退货率与动态闸门 CSV（含 246 款底层样本）：`G:\dingfeng-ai-zhongtai\data\benchmarks\退货率与经营约束基准表_v1.0\`
> - 标准选品上传模板与已审样板（Oura 双线 / 舞赛耳钉双线 / B07R5DMHGC）：`G:\dingfeng-ai-zhongtai\data\dingfeng_exclusive\` 及 `data\drive\02_鼎丰运营与选品输出\`

## Founder Hard Rule: Unit-Price Competitiveness Gate (单件性价比定价铁律 · 2026-12-11 固化)

Before approving ANY pricing tier or unit-economics P&L, normalize both our proposal and the direct page-1 benchmark competitor to **per-piece / per-unit price of the same material & form**:
- **Standard Competitive Market (常规竞争)**：Our normalized per-unit price MUST be **≤ 80% (≤ 0.80×)** of the direct benchmark competitor's per-unit price.
- **High-Competition / Strong-Incumbent Market (强竞争：竞品广告占比高，且页面质量、产品品质与变体完整度俱佳)**：Our normalized per-unit price MUST be **≤ 60% (≤ 0.60×)** of the benchmark competitor's per-unit price to establish decisive value-for-money conversion advantage.
- **Veto / Redesign Trigger**：If our target selling price fails the 0.80× / 0.60× unit-price gate AND lowering price (or raising pack count) breaks either KILL 04 (< $9.99) or the Net Margin / $15,000 6-month profit floor, immediately **KILL** the proposal or redesign the material/pack structure (e.g. `OP-02` 5-pack ceramic cover vs sylacor 4-pack $14.40/$3.60-per-pc -> KILLED; `OP-01` 2 copper CZ rings + 3 clear covers = 5 pcs @ $15.99 = $3.20/pc = 56.5% of BandRain $5.66/pc -> Strong GO).

Run a structured, data-grounded go/no-go product selection audit for Amazon US jewelry using the Dingfeng and Lingxi 2.1 methodology (calibrated against Yajie Group's US jewelry parent ASINs, including the 246-ASIN / 1.03M-unit 90-day mature sub-category benchmark, and backtested on Dingfeng's live parent ASINs).

## When to Use

- Evaluating one or more new Amazon US jewelry product proposals (with or without factory COGS).
- Screening candidate niches against the Jewelry Kill List and High-Return Attribute Tags (T1–T6) before investing in tooling, samples, or initial FBA stock.
- Stress-testing pricing, gross margin, break-even TACOS, return-loss reserve, and variation depth for earrings, rings, necklaces, bracelets, piercing jewelry, or wearable-hardware accessories.
- Auditing whether a newly launched product (30 to 45 days live) should scale, iterate, or trigger the circuit breaker.

## Steps

### 1. Gather Live Market Evidence

Query live US market demand, top competitors, pricing, monthly sales, review density, and keyword purchase rates via SellerSprite MCP (initialize a session first, then call keyword/product tools) or web search. Never rely on static assumptions alone when live US Amazon pricing and search volume are available.

### 2. Classify the Track (3-Track Routing)

Assign each proposal to one of three tracks, because conversion and variation thresholds differ sharply by track:

- Track 1 (Top Priority): Hardware-Ecosystem Accessory Blue Ocean. Jewelry-style accessories riding a fast-growing smart wearable ecosystem (such as Oura Ring Gen 3/4/5 stacking rings or protective covers). High price ($19.99 to $29.99), lower CPC, tolerates lower CVR (5%+) if TACOS stays at or below 16% and net margin exceeds 22%.
- Track 2 (Core Engine): Mature Red-Ocean Self-Driven Sniping. Large established jewelry categories entered via a dual-gene combination: at least one physical pain-point anchor (hypoallergenic surgical steel/titanium, flat-back sleep comfort, clip-on/magnetic non-pierced, body piercing, or real 925 sterling silver) PLUS a multi-pack/stack bundle (3 to 25 pieces) that locks return rate below 5%.
- Track 3 (Restricted Exception): Dual-Pain-Point Material Upgrade. High-ticket ($19.99 to $32.99) material-upgraded classics (such as all-titanium lightweight + moissanite men's band). Allowed only when solving two clear pain points simultaneously and strictly capping size variants.

### 3. Screen Against Kill List 1.0 (Veto Gates)

Check all six veto rules before calculating profit. Any unqualified hit triggers a Reject or Mandatory Redesign:

- KILL 01 (Generic Plated Hoops/Studs): Reject standard 14K gold-plated huggies, plain hoops, or basic CZ studs with no functional pain-point anchor (90-day live benchmark confirms hoops have the lowest core-category net margin at 6.9% P50 and 18.9% TACOS).
- KILL 02 (Late Me-Too Flat-Back Earrings): Reject standard 3 to 15 pair flat-back sets without a sharp audience cut (such as girls/kids sensitive ears) or oversized visual pack differentiation (25+ pieces).
- KILL 03 (High-SKU Sized Rings & Fake Bridal Sets): Reject multi-size (Size 6 to 14) rings and fake travel wedding sets due to 10% to 32% sizing return rates and 90 to 248 day inventory drag. Exceptions: Track 1 hardware-ecosystem rings (with strict size-guide/fit QA), non-sized toe/adjustable rings, or Track 3 dual-pain-point bands capped at 20 to 25 core SKUs (cutting tail sizes).
- KILL 04 (Sub-$9.99 Low-Ticket Grind): Reject non-consumable items priced below $9.99 (insufficient ad margin under FBA fees). Target launch band: $12.99 to $19.99 for Track 2, $19.99 to $29.99 for Track 1 and Track 3.
- KILL 05 (Moissanite Pseudo-Premium & Fragile Threading): Reject moissanite on generic hoops, studs, or belly rings where shoppers resist paying a premium, and reject mechanically fragile piercing closures (such as poorly machined internally threaded nose rings) prone to sub-4.1 star ratings.
- KILL 06 (45-Day Launch Circuit Breaker): Cap initial test ad spend at $1,500 over 30 to 45 days. If natural order share fails to cross 35% (target 53%+) or CVR falls below track floor, halt ads and liquidate instead of restocking.

### 4. Score High-Return Attribute Tags (T1–T6) & Sub-Category Benchmarks

Never apply a flat 15% return assumption. Tag every candidate against the 6 empirical return-risk drivers calibrated on 234 pure jewelry parent ASINs (1.01M units):

- T1 强场景/脉冲型 (Occasion / Event-Driven — Bridal, Prom, Party, Gift Sets): P50 11.5% / P80 14.9% (2.9x daily wear's 4.0%). Requires strict stock-depth cap and tamper-evident seal to curb post-event wardrobing.
- T2 高客单价 (High Price >= $20 Inflection): P50 jumps from 4.2%–4.8% ($10–$19.99) to 10.9% / P80 20.1% at >= $20. Shoppers under $15 rarely bother returning; crossing $20 activates return intent (requires >= 10% return-loss reserve, offset by higher margin cushion).
- T3 强尺码敏感 (Hard Size-Sensitive — Ring Size, Chain Length, Wrist Fit): P50 8.5% / P80 12.8% vs 4.1% free-size. Requires cutting tail sizes (<= 15–25 core SKUs), adding extender chains/adjustable fits, and real-measurement sizing cards.
- T4 单款孤品 (Single-Item vs Multi-Pack Buffer): Single-item listings lack defect/fit tolerance. Proven strongly in flat-back piercing (Single P80 5.3% / 9.2% margin vs Multi-pack P80 4.0% / 15.0% margin) and rings/enhancers (Single P50 10.6% / 12.3% margin vs Multi-pack P50 7.3% / 16.7% margin). Boundary exception: Do NOT force multi-packs on low-ticket nose/belly rings already under ~$11 (where single-item return is only 3.0% and bundling pushes price toward the return-friction threshold).
- T5 高期待材质验证 (Expectation-Gap Materials — Moissanite / 925 Silver): Moissanite P50 8.1% (P80 11.5%) vs stainless steel 4.2%, driven by diamond-tester/carat-size expectations rather than breakage (only 26.5% unsellable; 73.5% resalable). Require ear-scale photos and clear spec/certificate copy.
- T6 卫生/拆封全损 (Unsellable-on-Open Loss Multiplier): Nose rings (64.8% unsellable), belly rings (67.1%), ear cuffs/clips (56.1%), and bridal sets (79.5%) turn each return into 2.5x–3x the loss of moissanite (23.0%). Mandate transparent see-through tamper-evident packaging so buyers inspect size/color before breaking the seal.

Tag-Stacking Return-Loss & Approval Gate (Count of T1–T5):

- 0–1 Tags (Safe Zone, P50 3.7% / P80 6.3%–6.8%): Reserve 4.5% return loss in P&L; ops red line at 6.5%–7%.
- 2 Tags (Caution Zone, P50 7.8% / P80 10.7%): Reserve 9.0% return loss in P&L; ops red line at 11%; require explicit packaging/sizing mitigation before launch.
- >= 3 Tags (High-Risk Zone, P50 11.5% / P80 14.9%): Reserve 12.0%+ return loss in P&L; allow ONLY if stress-tested Net Margin >= 15% AND product is NOT a T6 high-unsellable hygiene item—otherwise Red-Light Reject.

### 5. Enforce Variation Matrix & Unit Economics Stress Test

Check variation discipline and run a transparent landed-cost P&L calculation in USD (convert RMB COGS at 7.2 unless specified otherwise):

- Variation Discipline: Multi-pack/set listings stay at 1 to 4 variants (fast 20 to 50 day turnover); base material/chain listings stay at 8 to 25 variants; sized ring exceptions must never exceed 25 core SKUs on first batch (never launch 45 to 60 SKUs upfront).
- Unit Economics Formula: Calculate Net Profit = Selling Price - Referral Fee (15%) - FBA Fee ($3.30 to $3.80 for light jewelry) - Landed COGS (full material + labor for precious metals + ~$0.40 to $0.70 freight & packaging) - Ad Cost (stress-test at 15% TACOS) - Return Loss (Tag/Category Return Rate x (FBA fee + Category Unsellable % x Landed COGS)). Use real category unsellable % (e.g., ~23% moissanite, ~28%–38% rings/flat-back, ~56%–67% ear-cuffs/nose/belly, ~80% bridal sets) rather than a flat 50% guess.
- Pass Thresholds: Target Net Margin >= 18% (Track 1/3 >= 22%), Price-Tiered CVR target (>= 12% for $10 to $15 Track 2; >= 5% for $20 to $30 Track 1/3), Natural Order Share target >= 53%, and 6-month cumulative profit potential >= $15,000 per parent ASIN.

### 6. Deliver Go / Conditional Go / Kill Verdict

Present a concise executive scorecard for each candidate covering:

- Track assignment, Kill List 1.0 result, and T1–T6 Return-Risk Tag Score (0–1 Safe / 2 Caution / >=3 High-Risk + T6 unsellable flag).
- Live US market demand, price band, and competitive gap.
- Unit economics table (COGS, target price, stress-tested net margin at 15% TACOS, tag-adjusted return rate, and category unsellable %).
- Exact launch specification if approved: recommended pack count, SKU/size cap, visual/packaging differentiation hook, and 45-day circuit-breaker KPIs.

## Gotchas

- Never apply the 12% CVR rule blindly to $20 to $30 high-ticket or smart-ring ecosystem products; always evaluate CVR jointly with CPC, ACOS, and dollar profit per unit.
- Never apply a flat 15% return rate or flat 50% unsellable assumption across categories; always use the T1–T6 tag-stacking model and category unsellable %.
- Never approve a 2-pack or 3-pack silver/titanium ring set without checking whether COGS forces the selling price above the market's willingness to pay (especially when RMB 40 to 50 COGS eats into $19.99 to $24.99 margin).
- Never launch full size runs (Size 5 to 14 across multiple colors = 40 to 60 SKUs) on batch 1; validate core sizes (women 6 to 9, men 8 to 11) first to avoid dead tail stock.
- Never expose internal API keys or credentials in reports or chat.
