---
name: dingfeng-dev-radar
description: "Discover, benchmark, and generate high-win-rate Amazon US product opportunities using Yashengweige's 8 core development iron laws upgraded with AI combinatorial discovery, 50/50 dual-radar scanning, and Dingfeng's dynamic return-risk gates. Use whenever the user asks to run daily or periodic product opportunity discovery, scan Yashengweige or benchmark competitor stores, reverse-engineer benchmark seller strategies, apply the 15-axis innovation checklist (bulk, size, audience, scenario, theme, material, with/kit/set/and combos), mine high multi-unit purchase rate (多购率) opportunities, or build a product development discovery sheet (开发探测表)."
---

# dingfeng-dev-radar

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
> - 创新方向 checklist 1.1（16 张带 ABA 权重词典 CSV，含人群/场景/功能/主题/色系/材质/尺寸）：`G:\dingfeng-ai-zhongtai\data\radar_dictionaries\创新方向checklist_1.1\`
> - 亚声威格 432 品牌库（含 25 饰品活跃店 CSV）：`G:\dingfeng-ai-zhongtai\data\radar_dictionaries\亚声威格品牌名库\`
> - 亚声威格 2022–2024 业务信息整理全文：`G:\dingfeng-ai-zhongtai\docs\2022-2024年业务信息整理-全量文本版.md`
> - 首版双雷达产出对照与 OP-01~OP-18 机会池 CSV：`G:\dingfeng-ai-zhongtai\data\dingfeng_exclusive\亚声威格饰品打法对照与机会探测表_v1.0\`

## Founder Hard Rule: Unit-Price Competitiveness Pre-Filter (单件性价比 8 折 / 6 折预筛铁律 · 2026-12-11 固化)

During Step 2 (Decode & Pre-Filter) of every radar scan, never recommend a "Go 立即深调" price band without checking normalized per-unit price against the strongest page-1 competitor:
- **Standard competition**：Normalized per-unit price **≤ 0.80×** benchmark competitor's per-unit price.
- **Strong incumbent (high ad share + strong listing/video/product quality/variants)**：Normalized per-unit price **≤ 0.60×** benchmark competitor's per-unit price.
- Flag any candidate that cannot clear the 0.80× / 0.60× gate while maintaining ≥ 30% gross margin / ≥ 18%–22% net margin as **KILL / Pack-Redesign Required** before handing off to `dingfeng-jewelry-selection-v2`.

Front-end Amazon US product opportunity discovery and benchmark-validation engine. Inherits Yashengweige's (亚声威格) 8 proven medium-to-long-tail development iron laws and upgrades them with AI combinatorial scanning, 50/50 dual-radar sourcing, and pre-launch T1-T6 return-risk filtering so Dingfeng and Yajie can outperform traditional human-driven catalog teams.

## When to Use

- Running daily or weekly opportunity discovery (target: screen 100 candidates down to high-conviction Go/Test pitches).
- Scanning Yashengweige's 25 jewelry brands or broader benchmark brands to reverse-engineer what actually works right now rather than blindly copying.
- Generating differentiated product concepts from the 15-axis innovation checklist and ABA-weighted dictionaries (audience, disease/pain, scenario, function, theme, color palette, size, material).
- Mining internal high multi-unit purchase rate (多购率 >= 10%) SKUs and low-AO (< 0.1) competitor niches for upward pack-count or size-extension launches.
- Producing a standardized Development Discovery & Benchmark Comparison Sheet (开发探测表) that hands off cleanly to dingfeng-jewelry-selection-v2.

## Core Methodology: Yashengweige's 8 Iron Laws (Inherited)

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

## Transcendence Layer: 5 Upgrades to Beat Yashengweige

Overlay these 5 AI-native advantages on every candidate before recommending launch:

1. Pre-Launch Return & Unsellable Veto (Anti-Overstock): Filter every candidate immediately through Yajie's dynamic sub-category return benchmarks and T1-T6 high-return tags (T1 occasion, T2 price >= $20 inflection, T3 hard size, T4 single-item vs multi-pack, T5 expectation-gap material, T6 hygiene unsellable > 55%). Reject apparent blue oceans that hide 12%+ returns or 65%+ unsellable loss without a physical packaging fix.
2. Jewelry Bulk Boundary Rule: Apply multi-pack expansion aggressively in flat-back piercing and stacking/regular rings (proven to lower returns and lift net margin by 4.4-5.8pp), but do NOT force bulk packs onto sub-$11 nose or belly rings where single units already sit below the return-friction line and bundling pushes price into higher return sensitivity.
3. Hardware Ecosystem + Aesthetic Premium Moat: Pair Yashengweige's mid-tail engine (Track 2 base) with Track 1 smart-wearable ecosystem accessories (Oura/smart-ring stacking bands, 22%+ net margin) and founder-curated aesthetic differentiation in the $15-$30 tier where mass-catalog competitors are structurally weak.
4. 50/50 Dual-Radar Sourcing: Split discovery bandwidth 50% on Giant Validation Radar (live scanning Yashengweige's 25 jewelry brands plus cross-category iron-law exemplars to decode active winning mechanics) and 50% on Leading Signal Radar (internal high-multi-buy SKUs, new hardware launches, social/TikTok micro-trends, and rising ABA search terms).
5. Closed-Loop Ops Data Bus: Pull weekly ops feedback (child-ASIN return spikes, 1-3 star VOC pain points, exact Top-of-Search CTR < 5% friction, and 45-day $1,500 launch circuit-breaker postmortems) directly into next week's redesign and product-line extension queue.

## Workflow Steps

### 1. Run 50/50 Dual-Radar Scan

- Giant Validation (50%): Query SellerSprite MCP across Yashengweige's 25 jewelry brands (SATINIOR, Hicarer, Yaomiao, Batiyeer, Ecally, Inbagi, Glenmal, Quelay, Henoyso, Haysandy, taiyin, Aurelema, Sureio, MTLEE, Fumete, Huquary, Highergo, Kigeli, Junkin, Juexica, Jadive, Lenwen, JenPen, mudder, Bonuci). If jewelry sample volume is sparse, simultaneously pull high-velocity cross-category Yashengweige exemplars (from their core brands) that demonstrate Bulk, Size, Audience/Scenario, Theme, or with/kit/set/and combos, and map each mechanic into US jewelry.
- Leading Signals (50%): Combine internal Sellfox high-velocity/high-return-pain SKUs, SellerSprite low-review Hot New (reviews < 30, monthly sales >= 300, pack >= 2), and 15-axis combinatorial prompts.

### 2. Decode Iron-Law Mechanics & Tag Risks

For each benchmark ASIN or candidate, record:

- Matched Iron Law: Which of the 8 laws drives its sales (Bulk Ladder, Size Extension, Audience/Scenario Migration, Theme/Color Palette, with/kit/set/and Combo, Low-AO Pocket, etc.).
- Transcendence Angle: How Dingfeng/Yajie beats it (Track 1 hardware ecosystem, material/pain-point upgrade, aesthetic/3D visual upgrade, tamper-evident packaging, or better pack-count tier).
- Pre-Filter Tags: Assign Track (1/2/3), T1-T6 return tags, expected return tier, and Kill List 1.0 check.

### 3. Deliver Development Discovery Sheet (开发探测表) & Handoff

Output a structured Excel workbook (following system:excel-processing) or concise decision table containing:

- Sheet 1: 亚声威格饰品实盘对照 (live brand/ASIN metrics, matched iron law, weaknesses we can beat).
- Sheet 2: 亚声威格跨类目铁律标杆与饰品迁移映射 (non-jewelry exemplars decoded into concrete jewelry innovation directions).
- Sheet 3: 鼎丰/亚杰饰品高胜率机会探测池 (ranked candidate opportunities with Track, T1-T6 risk score, target price/pack, differentiation hook, and Go/Deep-Dive/Kill recommendation).

Hand off approved Deep-Dive candidates directly into dingfeng-jewelry-selection-v2 for full factory COGS and unit-economics verification.

## Gotchas

- Never copy a Yashengweige ASIN verbatim; always extract the underlying demand mechanic and upgrade material, aesthetics, packaging, or return-control structure.
- Never extrapolate a bulk-pack rule blindly into sub-$11 hygiene piercing items without checking T4/T6 unsellable loss.
- Never mix Dingfeng and Lingxi internal store reports when pulling internal leading signals; tag company ownership cleanly on shared statistical benchmarks only.
- Never expose internal API keys or credentials in scripts, workbooks, or chat.
