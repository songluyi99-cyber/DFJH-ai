(function () {
  "use strict";

  const kwState = {
    shop: "",
    asin: "",
    doc: null,
    suggestedKws: [],
    suggestedAsins: [],
    stage: "comps", // 'comps' | 'keywords' | 'roots' | 'copy' | 'ppc'
    kwTierFilter: "ALL",
    kwSortBy: "default", // 'default' | 'vol' | 'coverage' | 'yellow' | 'purchase' | 'bid' | 'spr' | 'own_rank'
    kwSortDir: "desc",
    kwSearch: "",
    rootBucketFilter: "",
    loadingMsg: "",
    savedList: [],
    quota: null,
  };

  const esc = (s) => String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  const fmtInt = (v) => Number(v || 0).toLocaleString("en-US");
  const byteLen = (s) => new Blob([String(s || "")]).size;

  function toast(msg) {
    const t = document.getElementById("toast");
    if (!t) return;
    t.textContent = msg;
    t.classList.add("show");
    clearTimeout(t._tm);
    t._tm = setTimeout(() => t.classList.remove("show"), 2600);
  }

  function renderYellowDots(flags) {
    const arr = Array.isArray(flags) ? flags : [false, false, false, false];
    const labels = ["Top3", "Top8", "Top16", "首页"];
    return `<span class="y-dots" title="Ecomtool 四黄指标：前3 / 前8 / 前16 / 首页自然占坑">${arr.map((on, i) => `<span class="ydot ${on ? "on" : ""}" title="${labels[i]}:${on ? "达标" : "未达"}"></span>`).join("")}</span>`;
  }

  function renderKwLibInto(containerId) {
    const root = document.getElementById(containerId);
    if (!root) return;
    kwState._containerId = containerId;
    const d = kwState.doc;
    const st = (d && d.stats) || {};
    const hasKws = !!(d && d.keywords && d.keywords.length);
    const hasComps = !!(d && d.competitors && d.competitors.length);
    const selComps = hasComps ? d.competitors.filter((c) => c.selected).length : 0;

    const stepper = `
      <div class="kw-stepper">
        <button class="kw-step ${kwState.stage === "comps" ? "active" : ""}" onclick="window.KwLib.setStage('comps')">
          <span class="kw-step-num">1</span> 竞品抓取与人工确认 ${hasComps ? `<span class="badge b-indigo">${selComps}/${d.competitors.length}</span>` : ""}
        </button>
        <button class="kw-step ${kwState.stage === "keywords" ? "active" : ""}" onclick="window.KwLib.setStage('keywords')">
          <span class="kw-step-num">2</span> 全量词库 &amp; 四黄分层 ${hasKws ? `<span class="badge b-green">${d.keywords.length}词</span>` : ""}
        </button>
        <button class="kw-step ${kwState.stage === "roots" ? "active" : ""}" onclick="window.KwLib.setStage('roots')">
          <span class="kw-step-num">3</span> 词根拆解 &amp; 提前否定 ${d && d.roots && d.roots.length ? `<span class="badge b-amber">${st.relevant_roots || 0}正/${st.irrelevant_roots || 0}否</span>` : ""}
        </button>
        <button class="kw-step ${kwState.stage === "copy" ? "active" : ""}" onclick="window.KwLib.setStage('copy')">
          <span class="kw-step-num">4</span> Ecomtool 埋词检测 ${hasKws ? `<span class="badge b-indigo">覆盖${st.copy_vol_coverage_pct || 0}%</span>` : ""}
        </button>
        <button class="kw-step ${kwState.stage === "ppc" ? "active" : ""}" onclick="window.KwLib.setStage('ppc')">
          <span class="kw-step-num">5</span> 广告分批架构 &amp; 导出
        </button>
        <div style="margin-left:auto;display:flex;align-items:center;gap:6px;">
          ${d && d.quota_remaining != null ? `<span class="badge b-slate num">卖精MCP余量 ${d.quota_remaining}</span>` : ""}
          ${hasKws ? `<a class="btn-sm btn-primary" href="/api/kwlib/export/${encodeURIComponent(kwState.shop)}/${encodeURIComponent(kwState.asin)}" download>📥 导出6表Excel</a>` : ""}
        </div>
      </div>`;

    if (kwState.loadingMsg) {
      root.innerHTML = stepper + `<div class="card"><div class="empty-state" style="padding:36px;">⏳ ${esc(kwState.loadingMsg)}</div></div>`;
      return;
    }

    let bodyHtml = "";
    if (kwState.stage === "comps") bodyHtml = renderStageComps(d);
    else if (kwState.stage === "keywords") bodyHtml = renderStageKeywords(d);
    else if (kwState.stage === "roots") bodyHtml = renderStageRoots(d);
    else if (kwState.stage === "copy") bodyHtml = renderStageCopy(d);
    else if (kwState.stage === "ppc") bodyHtml = renderStagePpc(d);

    root.innerHTML = stepper + bodyHtml;
  }

  function renderStageComps(d) {
    const defKws = (d && d.core_keywords && d.core_keywords.length ? d.core_keywords : kwState.suggestedKws).join(", ");
    const defAsins = (d && d.seed_asins && d.seed_asins.length ? d.seed_asins : kwState.suggestedAsins).join(", ");
    const defBsr = (d && d.bsr_max) || 100000;
    const comps = (d && d.competitors) || [];
    const selList = comps.filter((c) => c.selected);
    const strongCnt = selList.filter((c) => c.tier === "强势同款").length;
    const newCnt = selList.filter((c) => c.tier === "高潜新品").length;

    const compRows = comps.map((c) => {
      const tCls = c.tier === "强势同款" ? "b-indigo" : (c.tier === "高潜新品" ? "b-green" : "b-slate");
      const sCls = c.ai_score >= 75 ? "text-green" : (c.ai_score >= 55 ? "text-amber" : "text-red");
      const growthTxt = c.sales_growth ? `${c.sales_growth > 0 ? "+" : ""}${Math.round(c.sales_growth * 100)}%` : "—";
      return `
        <tr class="${c.selected ? "tr-hero" : ""}">
          <td style="text-align:center;">
            <input type="checkbox" ${c.selected ? "checked" : ""} onchange="window.KwLib.toggleComp('${esc(c.asin)}', this.checked)" />
          </td>
          <td>
            <div style="display:flex;align-items:center;gap:7px;">
              ${c.image_url ? `<img src="${esc(c.image_url)}" referrerpolicy="no-referrer" style="width:36px;height:36px;border-radius:6px;object-fit:cover;border:1px solid #e2e8f0;" loading="lazy" />` : `<div style="width:36px;height:36px;border-radius:6px;background:#f1f5f9;display:flex;align-items:center;justify-content:center;">📦</div>`}
              <div style="min-width:0;">
                <div style="display:flex;align-items:center;gap:4px;flex-wrap:wrap;">
                  <strong class="num">${esc(c.asin)}</strong>
                  <span class="badge b-slate">${esc(c.brand)}</span>
                  ${(c.variations && c.variations > 1) ? `<span class="badge b-green" style="font-size:10px;" title="反查时将自动展开该父体下全部 ${c.variations} 个子变体（含主推/配色/尺码）">🔗 全展开${c.variations}子体</span>` : ""}
                  ${(c.sources || []).map((src) => `<span class="badge b-indigo" style="font-size:10px;">${esc(src)}</span>`).join("")}
                </div>
                <div class="text-muted" style="font-size:11px;max-width:300px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${esc(c.title)}">${esc(c.title)}</div>
                <div style="font-size:10.5px;color:#475569;">${esc(c.ai_reason || "")}</div>
              </div>
            </div>
          </td>
          <td>
            <select class="fb-select" style="padding:3px 5px;font-size:11px;" onchange="window.KwLib.setCompTier('${esc(c.asin)}', this.value)">
              <option value="强势同款" ${c.tier === "强势同款" ? "selected" : ""}>🏆 强势同款</option>
              <option value="高潜新品" ${c.tier === "高潜新品" ? "selected" : ""}>🚀 高潜新品</option>
              <option value="弱势同款" ${c.tier === "弱势同款" ? "selected" : ""}>⚖️ 弱势同款</option>
            </select>
          </td>
          <td class="text-right num ${sCls}"><strong>${c.ai_score}分</strong></td>
          <td class="text-right num">${c.price > 0 ? "$" + c.price.toFixed(2) : "—"}</td>
          <td class="text-right num">${c.bsr > 0 ? "#" + fmtInt(c.bsr) : "—"}</td>
          <td class="text-right num"><strong>${fmtInt(c.monthly_sales)}</strong><div class="${c.sales_growth > 0 ? "text-green" : "text-muted"}" style="font-size:10.5px;">环比 ${growthTxt}</div></td>
          <td class="text-right num">${c.rating > 0 ? c.rating + "★" : "—"}<div class="text-muted" style="font-size:10.5px;">${fmtInt(c.reviews)}评 · ${esc(c.available_date || "—")}</div></td>
        </tr>`;
    }).join("");

    return `
      <div class="card">
        <div class="card-title">
          <span>🤖 第 1 步：AI + 卖精MCP 智能拓展高相关竞品（竞品找准找够，词库与四黄词才准！）</span>
          <span class="badge b-indigo">规则：大类 BSR ≤ 10万 + 包含高增长新品 + 人工确认锁池</span>
        </div>
        <div class="prof-form-grid" style="margin-top:0;padding-top:0;border-top:none;">
          <div class="prof-field">
            <label>核心属性词（逗号分隔，如 moissanite flat back earrings, titanium ear studs）</label>
            <input class="fb-input" id="kwCoreInput" value="${esc(defKws)}" placeholder="输入 1–3 个核心款式/材质属性词" />
          </div>
          <div class="prof-field">
            <label>人工种子竞品 ASIN（可选，粘贴 3–5 个你认准的核心竞对）</label>
            <input class="fb-input" id="kwSeedAsins" value="${esc(defAsins)}" placeholder="如 B0XXXXXXXX, B0YYYYYYYY" />
          </div>
        </div>
        <div class="fb-row" style="margin-top:10px;justify-content:space-between;">
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
            <label style="font-size:12px;">大类 BSR 上限：<input class="fb-input num" id="kwBsrMax" type="number" value="${defBsr}" style="width:92px;" /></label>
            <label style="font-size:12px;cursor:pointer;"><input type="checkbox" id="kwIncNew" checked /> 同步抓取近 6 月高增长新品</label>
            <button class="btn-sm btn-primary" onclick="window.KwLib.discoverCompetitors()">🤖 AI + 卖精MCP 识别抓取竞品（约耗3-4次）</button>
          </div>
          <div style="display:flex;align-items:center;gap:6px;">
            <input class="fb-input" id="kwManualAdd" style="width:210px;" placeholder="手工补录竞品ASIN（逗号分隔）" />
            <button class="btn-sm" onclick="window.KwLib.addManualAsins()">➕ 补录并校验</button>
          </div>
        </div>
      </div>

      ${comps.length ? `
        <div class="card">
          <div class="card-title">
            <span>✅ 人工确认竞品池（已勾选 <strong class="text-green">${selList.length}</strong> / ${comps.length} 个 · 上限 20 个｜强势同款 ${strongCnt} · 高潜新品 ${newCnt}）</span>
            <div style="display:flex;align-items:center;gap:7px;">
              <select class="fb-select" id="kwPagesSel" style="font-size:11.5px;">
                <option value="2">反查 200 词（约耗2-3次）</option>
                <option value="3" selected>反查 300 词（推荐·约耗3-4次）</option>
                <option value="4">反查 400 词（深度·约耗4-5次）</option>
              </select>
              <button class="btn-sm btn-primary" onclick="window.KwLib.buildLibrary()">🚀 锁定竞品池并反查全量词库 →</button>
            </div>
          </div>
          <div class="tbl-wrap tbl-compact">
            <table>
              <thead><tr>
                <th style="width:36px;text-align:center;">选</th><th>竞品 ASIN / 品牌 / 标题 / AI判定</th><th>强弱分层</th>
                <th class="text-right">AI匹配</th><th class="text-right">售价</th><th class="text-right">大类BSR</th>
                <th class="text-right">月销/增速</th><th class="text-right">评分/上架日</th>
              </tr></thead>
              <tbody>${compRows}</tbody>
            </table>
          </div>
        </div>` : `<div class="empty-state">请核对上方「核心属性词」或「人工种子竞品」，点击「🤖 AI + 卖精MCP 识别抓取竞品」开启第 1 步。</div>`}
    `;
  }

  function renderStageKeywords(d) {
    if (!d || !d.keywords || !d.keywords.length) {
      return `<div class="empty-state">尚未反查词库，请先在第 1 步勾选确认高相关竞品并点击「🚀 锁定竞品池并反查全量词库」。</div>`;
    }
    const st = d.stats || {};
    const tc = st.tier_counts || {};
    const tierOrd = { S: 0, A: 1, B: 2, C: 3, D: 4 };
    const kws = d.keywords.filter((k) => {
      if (kwState.kwTierFilter !== "ALL" && k.tier !== kwState.kwTierFilter) return false;
      if (kwState.kwSearch.trim() && !k.keyword.includes(kwState.kwSearch.trim().toLowerCase())) return false;
      return true;
    });

    const dir = kwState.kwSortDir === "asc" ? 1 : -1;
    const sb = kwState.kwSortBy || "default";
    if (sb !== "default") {
      kws.sort((a, b) => {
        let va = 0, vb = 0;
        if (sb === "vol") { va = a.vol || 0; vb = b.vol || 0; }
        else if (sb === "coverage") { va = a.coverage_pct || 0; vb = b.coverage_pct || 0; }
        else if (sb === "yellow") { va = (a.yellow_count || 0) * 1000 + (a.page1_cnt || 0) * 10 + (a.top3_cnt || 0); vb = (b.yellow_count || 0) * 1000 + (b.page1_cnt || 0) * 10 + (b.top3_cnt || 0); }
        else if (sb === "purchase") { va = a.purchase_rate || 0; vb = b.purchase_rate || 0; }
        else if (sb === "bid") { va = a.bid || 0; vb = b.bid || 0; }
        else if (sb === "spr") { va = a.spr || 0; vb = b.spr || 0; }
        else if (sb === "own_rank") {
          va = a.own_rank ? a.own_rank : 99999;
          vb = b.own_rank ? b.own_rank : 99999;
          return (va - vb) * (kwState.kwSortDir === "desc" ? 1 : -1);
        }
        if (va !== vb) return (va - vb) * dir;
        if ((b.vol || 0) !== (a.vol || 0)) return (b.vol || 0) - (a.vol || 0);
        return (tierOrd[a.tier] ?? 9) - (tierOrd[b.tier] ?? 9);
      });
    }

    const thSort = (field, label) => {
      const isOn = sb === field;
      const arrow = isOn ? (kwState.kwSortDir === "asc" ? " ↑" : " ↓") : " ↕";
      return `<th class="text-right" style="cursor:pointer;user-select:none;${isOn ? "color:#4f46e5;" : ""}" onclick="window.KwLib.setKwSort('${field}')" title="点击按${label}排序">${label}<span style="opacity:${isOn ? 1 : 0.45};">${arrow}</span></th>`;
    };

    const rows = kws.slice(0, 400).map((k) => {
      const tCls = k.tier === "S" ? "b-amber" : (k.tier === "A" ? "b-green" : (k.tier === "B" ? "b-indigo" : (k.tier === "D" ? "b-red" : "b-slate")));
      const varTip = k.matched_variants_cnt ? `共命中 ${k.matched_variants_cnt} 个竞品子变体（已按父体去重取最优排名）` : "";
      return `
        <tr>
          <td><span class="badge ${tCls}">${esc(k.tier)}级</span></td>
          <td>${renderYellowDots(k.yellow_flags)}</td>
          <td>
            <span class="kw-pill" onclick="window.copyText(${JSON.stringify(k.keyword).replace(/"/g, "&quot;")})" title="点击复制">${esc(k.keyword)}</span>
            ${(k.hit_neg_roots || []).length ? `<div style="margin-top:2px;">${k.hit_neg_roots.map((nr) => `<span class="badge b-red" style="font-size:10px;">含否根:${esc(nr)}</span>`).join(" ")}</div>` : ""}
          </td>
          <td class="text-right num"><strong>${fmtInt(k.vol)}</strong></td>
          <td class="text-right num" title="${esc(varTip)}">
            <strong>${k.coverage_pct}%</strong> <span class="text-muted">(${k.hit_cnt}/${st.confirmed_comps || 0})</span>
            <div style="height:4px;background:#e2e8f0;border-radius:99px;margin-top:2px;"><div style="width:${Math.min(100, k.coverage_pct)}%;height:100%;background:${k.coverage_pct >= 50 ? "#059669" : "#4f46e5"};border-radius:99px;"></div></div>
          </td>
          <td class="text-right num" title="去重父体最优自然位统计：Top3 / Top8 / Top16 / 首页Top48">${k.top3_cnt} / ${k.top8_cnt} / ${k.top16_cnt} / <strong>${k.page1_cnt}</strong></td>
          <td class="text-right num">${k.purchase_rate > 0 ? k.purchase_rate + "%" : "—"}</td>
          <td class="text-right num">${k.bid > 0 ? "$" + k.bid.toFixed(2) : "—"}</td>
          <td class="text-right num">${k.spr > 0 ? k.spr : "—"}</td>
          <td class="text-right num">${k.own_rank ? `<span class="badge b-green">#${k.own_rank}</span>` : `<span class="text-muted">未进前页</span>`}</td>
        </tr>`;
    }).join("");

    const expVarTxt = st.expanded_variants && st.expanded_variants > (st.confirmed_comps || 0)
      ? `（已全展开 ${st.expanded_variants} 个子变体）` : "";

    return `
      <div class="kpi-grid" style="grid-template-columns:repeat(5,minmax(0,1fr));">
        <div class="kpi-card"><div class="kpi-label">反查全量关键词</div><div class="kpi-value num">${st.total_keywords || 0}</div><div class="kpi-sub">${st.confirmed_comps || 0} 竞品父体${expVarTxt}</div></div>
        <div class="kpi-card"><div class="kpi-label">🟡 S级·四黄核心词</div><div class="kpi-value num text-amber">${tc.S || 0}</div><div class="kpi-sub">标题前段 + 首批精准必打</div></div>
        <div class="kpi-card"><div class="kpi-label">🟢 A级·二阶四黄词</div><div class="kpi-value num text-green">${tc.A || 0}</div><div class="kpi-sub">首批/二批精准 + 五点埋词</div></div>
        <div class="kpi-card"><div class="kpi-label">🔵 B级·中度拓展词</div><div class="kpi-value num" style="color:#4f46e5;">${tc.B || 0}</div><div class="kpi-sub">ST 补漏 + 广泛拓词池</div></div>
        <div class="kpi-card"><div class="kpi-label">🚫 D级·不相关排除</div><div class="kpi-value num text-red">${tc.D || 0}</div><div class="kpi-sub">命中不相关词根，建议提前否</div></div>
      </div>

      <div class="card">
        <div class="card-title" style="flex-wrap:wrap;gap:8px;">
          <span>🔑 Ecomtool 升级版 · 全量关键词四黄分层矩阵（点击蓝词签复制 · 显示 ${kws.length} 词）</span>
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
            <input class="fb-input" id="kwSearchInput" style="width:170px;" placeholder="搜关键词..." value="${esc(kwState.kwSearch)}" oninput="window.KwLib.setKwSearch(this.value)" />
            <button class="qpill ${kwState.kwTierFilter === "ALL" ? "active" : ""}" onclick="window.KwLib.setKwTier('ALL')">全部 ${d.keywords.length}</button>
            <button class="qpill ${kwState.kwTierFilter === "S" ? "active" : ""}" onclick="window.KwLib.setKwTier('S')">🟡 S四黄 ${tc.S || 0}</button>
            <button class="qpill ${kwState.kwTierFilter === "A" ? "active" : ""}" onclick="window.KwLib.setKwTier('A')">🟢 A二阶 ${tc.A || 0}</button>
            <button class="qpill ${kwState.kwTierFilter === "B" ? "active" : ""}" onclick="window.KwLib.setKwTier('B')">🔵 B拓展 ${tc.B || 0}</button>
            <button class="qpill ${kwState.kwTierFilter === "C" ? "active" : ""}" onclick="window.KwLib.setKwTier('C')">⚪ C泛词 ${tc.C || 0}</button>
            <button class="qpill ${kwState.kwTierFilter === "D" ? "active" : ""}" onclick="window.KwLib.setKwTier('D')">🚫 D排除 ${tc.D || 0}</button>
          </div>
        </div>
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin:-4px 0 10px;font-size:11.5px;color:#64748b;">
          <span>排序方式（也可点击表头切换升/降序）：</span>
          <button class="qpill ${sb === "default" ? "active" : ""}" onclick="window.KwLib.setKwSort('default')">默认四黄分层</button>
          <button class="qpill ${sb === "vol" ? "active" : ""}" onclick="window.KwLib.setKwSort('vol')">🔥 月搜量${sb === "vol" ? (kwState.kwSortDir === "asc" ? " ↑" : " ↓") : " ↓"}</button>
          <button class="qpill ${sb === "coverage" ? "active" : ""}" onclick="window.KwLib.setKwSort('coverage')">📊 收录占比${sb === "coverage" ? (kwState.kwSortDir === "asc" ? " ↑" : " ↓") : " ↓"}</button>
          <button class="qpill ${sb === "yellow" ? "active" : ""}" onclick="window.KwLib.setKwSort('yellow')">🟡 四黄占坑${sb === "yellow" ? (kwState.kwSortDir === "asc" ? " ↑" : " ↓") : " ↓"}</button>
          <button class="qpill ${sb === "purchase" ? "active" : ""}" onclick="window.KwLib.setKwSort('purchase')">🛒 购买率${sb === "purchase" ? (kwState.kwSortDir === "asc" ? " ↑" : " ↓") : " ↓"}</button>
          <button class="qpill ${sb === "bid" ? "active" : ""}" onclick="window.KwLib.setKwSort('bid')">💰 参考CPC${sb === "bid" ? (kwState.kwSortDir === "asc" ? " ↑" : " ↓") : " ↓"}</button>
        </div>
        <div class="tbl-wrap tbl-compact">
          <table>
            <thead><tr>
              <th>分层</th><th>四黄标</th><th>关键词</th>
              ${thSort("vol", "月搜量")}
              ${thSort("coverage", "竞品收录占比")}
              ${thSort("yellow", "Top3/8/16/首页占坑")}
              ${thSort("purchase", "购买率")}
              ${thSort("bid", "参考CPC")}
              ${thSort("spr", "SPR")}
              ${thSort("own_rank", "本品自然位")}
            </tr></thead>
            <tbody>${rows || `<tr><td colspan="10"><div class="empty-state">无匹配关键词</div></td></tr>`}</tbody>
          </table>
        </div>
      </div>`;
  }

  function renderStageRoots(d) {
    if (!d || !d.roots || !d.roots.length) {
      return `<div class="empty-state">尚未生成词根分析，请先完成第 1、2 步。</div>`;
    }
    const relRoots = d.roots.filter((r) => r.status === "relevant" && (!kwState.rootBucketFilter || r.bucket === kwState.rootBucketFilter));
    const negRoots = d.roots.filter((r) => r.status === "irrelevant");
    const bigrams = (d.bigrams || []).filter((b) => b.status === "relevant").slice(0, 18);
    const buckets = Array.from(new Set(d.roots.filter((r) => r.status === "relevant").map((r) => r.bucket)));

    const relRows = relRoots.slice(0, 80).map((r) => `
      <tr>
        <td><span class="kw-pill" onclick="window.copyText('${esc(r.root)}')">${esc(r.root)}</span>${r.manual ? `<span class="badge b-green" style="font-size:9.5px;">人工</span>` : ""}</td>
        <td><span class="badge b-slate">${esc(r.bucket)}</span></td>
        <td class="text-right num"><strong>${r.importance}</strong></td>
        <td class="text-right num">${r.freq}</td>
        <td class="text-right num"><strong>${fmtInt(r.sum_vol)}</strong></td>
        <td class="text-right num">${r.avg_cov}%</td>
        <td class="text-right num">${r.sa_ratio}%</td>
        <td style="text-align:right;">
          <button class="btn-sm" style="padding:2px 7px;font-size:11px;color:#dc2626;border-color:#fecaca;" onclick="window.KwLib.toggleRoot('${esc(r.root)}','irrelevant')">🚫 标为不相关</button>
        </td>
      </tr>`).join("");

    const negRows = negRoots.map((r) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:6px 8px;border:1px solid #fecaca;background:#fffafa;border-radius:7px;margin-bottom:6px;">
        <div>
          <span class="kw-pill" style="background:#fee2e2;color:#991b1b;border-color:#fca5a5;" onclick="window.copyText('${esc(r.root)}')">${esc(r.root)}</span>
          <span class="num text-muted" style="font-size:11px;">词频${r.freq} · 搜量${fmtInt(r.sum_vol)} · 均收录${r.avg_cov}%</span>
          <div style="font-size:11px;color:#64748b;margin-top:2px;">${esc(r.reason)}（例：${esc((r.sample_kws || []).slice(0, 2).join(" / "))}）</div>
        </div>
        <button class="btn-sm" style="padding:2px 7px;font-size:11px;" onclick="window.KwLib.toggleRoot('${esc(r.root)}','relevant')">↩ 恢复相关</button>
      </div>`).join("") || `<div class="empty-state" style="padding:16px;">当前无标定不相关词根（可在左侧点击「🚫 标为不相关」加入提前否定库）</div>`;

    const allNegText = negRoots.map((r) => r.root).join("\n");

    return `
      <div class="grid-2">
        <div class="card">
          <div class="card-title">
            <span>🧩 高相关词根重要性排行（共 ${relRoots.length} 个 · 按相关性×加总搜索量×词频排序）</span>
          </div>
          <div class="quick-pills" style="margin-top:0;margin-bottom:10px;">
            <button class="qpill ${!kwState.rootBucketFilter ? "active" : ""}" onclick="window.KwLib.setRootBucket('')">全部分组</button>
            ${buckets.map((b) => `<button class="qpill ${kwState.rootBucketFilter === b ? "active" : ""}" onclick="window.KwLib.setRootBucket(${JSON.stringify(b).replace(/"/g, "&quot;")})">${esc(b)}</button>`).join("")}
          </div>
          <div class="tbl-wrap tbl-compact">
            <table>
              <thead><tr>
                <th>词根</th><th>属性分组</th><th class="text-right">重要性</th><th class="text-right">词频</th>
                <th class="text-right">加总搜索量</th><th class="text-right">均收录</th><th class="text-right">S/A占比</th><th class="text-right">人工纠偏</th>
              </tr></thead>
              <tbody>${relRows}</tbody>
            </table>
          </div>
        </div>

        <div>
          <div class="card">
            <div class="card-title">
              <span>🚫 不相关词根 &amp; 提前否定库（${negRoots.length} 个）</span>
              <div style="display:flex;gap:5px;">
                <button class="btn-sm" onclick="window.copyText(${JSON.stringify(allNegText).replace(/"/g, "&quot;")})">📋 复制全部否根</button>
                <button class="btn-sm btn-primary" onclick="window.KwLib.syncProfileNegs()">🧬 同步写入单品档案(飞书)</button>
              </div>
            </div>
            <div style="font-size:11.5px;color:#64748b;margin-bottom:8px;">开广告第一天直接将下方词根以 <strong>Negative Phrase（词组否定）</strong> 挂入自动/广泛活动，避免无效烧费；点击任意词根切换状态将实时重算四黄分层与埋词检测！</div>
            ${negRows}
          </div>

          <div class="card">
            <div class="card-title"><span>🔗 高频核心双词根（2-Gram 精准组合参考）</span></div>
            <div class="chip-wrap">
              ${bigrams.map((b) => `<span class="kw-pill" onclick="window.copyText('${esc(b.root)}')" title="词频${b.freq} · 加总搜量${fmtInt(b.sum_vol)}">${esc(b.root)} <span style="opacity:0.65;font-size:10.5px;">(${b.freq})</span></span>`).join("") || `<span class="text-muted">暂无双词根</span>`}
            </div>
          </div>
        </div>
      </div>`;
  }

  function renderStageCopy(d) {
    if (!d || !d.copy_audit || !d.copy_audit.length) {
      return `<div class="empty-state">尚未生成词根数据，请先完成第 1、2 步。</div>`;
    }
    const cd = d.copy_draft || { title: d.own_title || "", bullets: "", description: "", search_terms: "" };
    const bp = d.copy_blueprint || {};
    const tLen = (cd.title || "").length;
    const stBytes = byteLen(cd.search_terms || "");

    const auditRows = d.copy_audit.map((r) => `
      <tr class="${r.total_cnt === 0 ? "tr-bn" : ""}">
        <td><span class="kw-pill" onclick="window.copyText('${esc(r.root)}')">${esc(r.root)}</span></td>
        <td><span class="badge b-slate">${esc(r.bucket)}</span></td>
        <td class="text-right num">${r.freq}</td>
        <td class="text-right num"><strong>${fmtInt(r.sum_vol)}</strong></td>
        <td class="text-right num ${r.title_cnt > 0 ? "text-green" : "text-muted"}">${r.title_cnt}</td>
        <td class="text-right num ${r.st_cnt > 0 ? "text-green" : "text-muted"}">${r.st_cnt}</td>
        <td class="text-right num ${r.bullets_cnt > 0 ? "text-green" : "text-muted"}">${r.bullets_cnt}</td>
        <td class="text-right num ${r.desc_cnt > 0 ? "text-green" : "text-muted"}">${r.desc_cnt}</td>
        <td class="text-right num"><strong>${r.total_cnt}</strong></td>
        <td>${r.total_cnt > 0 ? `<span class="badge b-green">✅ 已埋</span>` : `<span class="badge b-red">🚨 漏埋</span>`}</td>
      </tr>`).join("");

    return `
      <div class="card" style="background:linear-gradient(180deg,#f8faff 0%,#fff 100%);border-color:#c7d2fe;">
        <div class="card-title">
          <span>✍️ 文案埋词顺序蓝图（融合林倩芬 &amp; 孙子琴实操规范）</span>
          <span class="badge b-indigo">当前高相关词根覆盖 ${bp.covered_count || 0}/${bp.total_checked || 0}（搜索量覆盖率 <strong>${bp.vol_coverage_pct || 0}%</strong>）</span>
        </div>
        <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;font-size:12px;">
          <div style="background:#fff;border:1px solid #e2e8f0;border-radius:8px;padding:9px 11px;">
            <div style="font-weight:700;color:#312e81;margin-bottom:4px;">1️⃣ 标题前 80 字符（黄金权重区）</div>
            <div class="text-muted" style="font-size:11px;margin-bottom:4px;">优先放相关性最高+搜索量最高的 S 级四黄核心词与差异化材质/结构词：</div>
            <div class="chip-wrap">${(bp.title_front_80 || []).map((k) => `<span class="kw-pill" onclick="window.copyText(${JSON.stringify(k).replace(/"/g, "&quot;")})">${esc(k)}</span>`).join("")}</div>
          </div>
          <div style="background:#fff;border:1px solid #e2e8f0;border-radius:8px;padding:9px 11px;">
            <div style="font-weight:700;color:#312e81;margin-bottom:4px;">2️⃣ 标题中后段 &amp; 五点描述</div>
            <div class="text-muted" style="font-size:11px;margin-bottom:4px;">补充尺寸、件数、佩戴部位、防过敏卖点与送礼场景长尾词根：</div>
            <div class="chip-wrap">${(bp.bullets_roots || []).slice(0, 10).map((k) => `<span class="chip">${esc(k)}</span>`).join("")}</div>
          </div>
          <div style="background:#fff;border:1px solid #e2e8f0;border-radius:8px;padding:9px 11px;">
            <div style="font-weight:700;color:#065f46;margin-bottom:4px;display:flex;justify-content:space-between;">
              <span>3️⃣ 后台 ST 漏埋自动拼串 (${bp.st_missing_bytes || 0}/250B)</span>
              <button class="btn-sm" style="padding:1px 6px;font-size:10.5px;" onclick="window.KwLib.applySuggestedSt()">一键填入ST</button>
            </div>
            <div style="font-family:monospace;font-size:11.5px;color:#0f172a;background:#ecfdf5;padding:6px 8px;border-radius:6px;word-break:break-word;">${esc(bp.st_missing_suggestion || "所有 Top60 高相关词根已全部覆盖！")}</div>
          </div>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-title">
            <span>📝 在线文案草稿编辑（修改后点检测即实时更新右表）</span>
            <button class="btn-sm btn-primary" onclick="window.KwLib.saveCopy()">💾 保存并重算埋词覆盖</button>
          </div>
          <div class="prof-field" style="margin-bottom:9px;">
            <label>标题 Title（当前 <strong class="num ${tLen > 200 ? "text-red" : ""}">${tLen}</strong> / 200 字符）</label>
            <textarea class="fb-input" id="cpTitle" rows="2" style="width:100%;">${esc(cd.title || "")}</textarea>
          </div>
          <div class="prof-field" style="margin-bottom:9px;">
            <label>后台 Search Terms（当前 <strong class="num ${stBytes > 250 ? "text-red" : "text-green"}">${stBytes}</strong> / 250 Bytes · 仅填标题五点未覆盖词根，空格分隔不加逗号）</label>
            <textarea class="fb-input" id="cpSt" rows="2" style="width:100%;">${esc(cd.search_terms || "")}</textarea>
          </div>
          <div class="prof-field" style="margin-bottom:9px;">
            <label>五点描述 5 Bullets（已自动拉取线上五点，可直接编辑测试）</label>
            <textarea class="fb-input" id="cpBullets" rows="6" style="width:100%;">${esc(cd.bullets || "")}</textarea>
          </div>
          <div class="prof-field">
            <label>详情 / A+ 文本 Description（可选）</label>
            <textarea class="fb-input" id="cpDesc" rows="3" style="width:100%;">${esc(cd.description || "")}</textarea>
          </div>
        </div>

        <div class="card">
          <div class="card-title">
            <span>✅ Ecomtool 埋词检测表（Top ${d.copy_audit.length} 高相关词根 · 标红为漏埋词）</span>
          </div>
          <div class="tbl-wrap tbl-compact" style="max-height:540px;overflow-y:auto;">
            <table>
              <thead><tr>
                <th>词根</th><th>分组</th><th class="text-right">词频</th><th class="text-right">加总搜量</th>
                <th class="text-right">标题</th><th class="text-right">ST</th><th class="text-right">五点</th><th class="text-right">详情</th>
                <th class="text-right">总计</th><th>状态</th>
              </tr></thead>
              <tbody>${auditRows}</tbody>
            </table>
          </div>
        </div>
      </div>`;
  }

  function renderStagePpc(d) {
    if (!d || !d.ppc_plan || !(d.ppc_plan.batch1_groups || []).length) {
      return `<div class="empty-state">尚未生成广告架构方案，请先完成第 1、2 步反查词库。</div>`;
    }
    const ppc = d.ppc_plan;
    const b1Html = (ppc.batch1_groups || []).map((g) => `
      <div class="acard p2" style="margin-bottom:10px;">
        <div class="acard-head">
          <div><span class="badge b-green">🚀 第1批 · SP精准(Exact)</span> <strong>分组：${esc(g.group)}</strong>（${g.keywords.length} 词）</div>
          <button class="btn-sm" onclick="window.copyText(${JSON.stringify(g.keywords.map((x) => x.keyword).join("\n")).replace(/"/g, "&quot;")})">📋 复制本组词</button>
        </div>
        <div class="tbl-wrap tbl-compact">
          <table>
            <thead><tr>
              <th>精准词</th><th>等级</th><th class="text-right">月搜量</th><th class="text-right">收录占比</th>
              <th class="text-right">购买率</th><th class="text-right">市场CPC</th><th class="text-right">建议初始Bid</th><th class="text-right">本品自然位</th>
            </tr></thead>
            <tbody>${g.keywords.map((k) => `
              <tr>
                <td><span class="kw-pill" onclick="window.copyText(${JSON.stringify(k.keyword).replace(/"/g, "&quot;")})">${esc(k.keyword)}</span></td>
                <td><span class="badge ${k.tier === "S" ? "b-amber" : "b-green"}">${esc(k.tier)}级</span></td>
                <td class="text-right num"><strong>${fmtInt(k.vol)}</strong></td>
                <td class="text-right num">${k.coverage_pct}%</td>
                <td class="text-right num">${k.purchase_rate > 0 ? k.purchase_rate + "%" : "—"}</td>
                <td class="text-right num">$${k.cpc}</td>
                <td class="text-right num text-green"><strong>$${k.suggest_bid}</strong></td>
                <td class="text-right num">${k.own_rank ? "#" + k.own_rank : "—"}</td>
              </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>`).join("");

    const b2Rows = (ppc.batch2_keywords || []).map((k) => `
      <tr>
        <td><span class="kw-pill" onclick="window.copyText(${JSON.stringify(k.keyword).replace(/"/g, "&quot;")})">${esc(k.keyword)}</span></td>
        <td><span class="badge b-indigo">${esc(k.tier)}级</span></td>
        <td class="text-right num">${fmtInt(k.vol)}</td>
        <td class="text-right num">${k.coverage_pct}%</td>
        <td class="text-right num">$${k.cpc}</td>
      </tr>`).join("");

    const negList = ppc.pre_neg_roots || [];

    return `
      <div class="card" style="background:#f8faff;border-color:#c7d2fe;">
        <div class="card-title">
          <span>🎯 广告分批投放架构（第1批精准 ${ppc.batch1_count || 0} 词 → 第2批中流量拓词 → 第3批后期泛词）</span>
          <a class="btn-sm btn-primary" href="/api/kwlib/export/${encodeURIComponent(kwState.shop)}/${encodeURIComponent(kwState.asin)}" download>📥 一键导出完整 6-Sheet Excel (.xlsx)</a>
        </div>
        <div style="font-size:12.4px;color:#1e1b4b;line-height:1.65;">
          <div><strong>🚀 第 1 批（冷启精准测词）：</strong>${esc(ppc.batch1_strategy)}</div>
          <div><strong>🌱 第 2 批（中流量高相关拓词）：</strong>${esc(ppc.batch2_strategy)}</div>
          <div><strong>🌊 第 3 批（后期大词/泛词放量）：</strong>${esc(ppc.batch3_strategy)}</div>
        </div>
      </div>

      <div class="grid-2">
        <div>
          <div class="card">
            <div class="card-title"><span>🚀 第 1 批 · 10–20 个四黄/二阶四黄精准测试组（按词根与流量大小拆组）</span></div>
            ${b1Html}
          </div>
        </div>
        <div>
          <div class="card" style="border-left:4px solid #dc2626;">
            <div class="card-title">
              <span>✂️ 开跑首日提前否定词根包（Negative Phrase · ${negList.length} 个）</span>
              <button class="btn-sm" onclick="window.copyText(${JSON.stringify(negList.join("\n")).replace(/"/g, "&quot;")})">📋 一键复制否定词根</button>
            </div>
            <div class="chip-wrap">
              ${negList.map((nr) => `<span class="chip chip-red" style="cursor:pointer;" onclick="window.copyText('${esc(nr)}')">${esc(nr)}</span>`).join("") || `<span class="text-muted">暂无不相关词根</span>`}
            </div>
          </div>

          <div class="card">
            <div class="card-title">
              <span>🌱 第 2 批 · 中流量高相关词组/广泛拓词池（${(ppc.batch2_keywords || []).length} 词）</span>
              <button class="btn-sm" onclick="window.copyText(${JSON.stringify((ppc.batch2_keywords || []).map((x) => x.keyword).join("\n")).replace(/"/g, "&quot;")})">📋 复制全部</button>
            </div>
            <div class="tbl-wrap tbl-compact">
              <table>
                <thead><tr><th>关键词</th><th>等级</th><th class="text-right">月搜量</th><th class="text-right">收录占比</th><th class="text-right">参考CPC</th></tr></thead>
                <tbody>${b2Rows || `<tr><td colspan="5"><div class="empty-state">无</div></td></tr>`}</tbody>
              </table>
            </div>
          </div>

          <div class="card">
            <div class="card-title"><span>🌊 第 3 批 · 后期泛词/大词拓词观察池（${(ppc.batch3_keywords || []).length} 词）</span></div>
            <div class="chip-wrap">
              ${(ppc.batch3_keywords || []).map((k) => `<span class="chip" title="月搜${fmtInt(k.vol)}">${esc(k.keyword)} (${fmtInt(k.vol)})</span>`).join("") || `<span class="text-muted">暂无后期泛词</span>`}
            </div>
          </div>
        </div>
      </div>`;
  }

  async function mountForListing(shop, asin, containerId) {
    kwState.shop = shop;
    kwState.asin = asin;
    kwState.loadingMsg = "正在加载该产品的关键词与词根库...";
    kwState.stage = "comps";
    kwState.kwTierFilter = "ALL";
    kwState.kwSearch = "";
    kwState.rootBucketFilter = "";
    renderKwLibInto(containerId);
    try {
      const res = await fetch(`/api/kwlib/${encodeURIComponent(shop)}/${encodeURIComponent(asin)}`);
      const j = await res.json();
      kwState.loadingMsg = "";
      kwState.doc = j.doc || null;
      kwState.suggestedKws = j.suggested_keywords || [];
      kwState.suggestedAsins = j.suggested_asins || [];
      if (kwState.doc && kwState.doc.keywords && kwState.doc.keywords.length) {
        kwState.stage = "keywords";
      } else {
        kwState.stage = "comps";
      }
      renderKwLibInto(containerId);
    } catch (e) {
      kwState.loadingMsg = "";
      toast("加载词库失败：" + e.message);
      renderKwLibInto(containerId);
    }
  }

  async function renderHub(containerId, listingsIndex) {
    const root = document.getElementById(containerId);
    if (!root) return;
    root.innerHTML = `<div class="empty-state">正在加载已建词库总览...</div>`;
    let saved = [];
    try {
      const r = await fetch("/api/kwlib/list");
      const j = await r.json();
      saved = j.items || [];
    } catch (_e) {}

    const savedCards = saved.map((x) => `
      <tr class="clickable" onclick="window.KwLib.openHubItem('${esc(x.shop_label)}','${esc(x.parent_asin)}')">
        <td><span class="badge b-dark">${esc(x.shop_label)}</span> <strong>${esc(x.short_name)}</strong> <span class="num text-muted">${esc(x.parent_asin)}</span></td>
        <td class="text-right num">${x.comp_count} 个竞品</td>
        <td class="text-right num"><strong>${x.kw_count}</strong> 词</td>
        <td class="text-right num"><span class="badge b-amber">S四黄 ${x.s_count}</span> <span class="badge b-green">A二阶 ${x.a_count}</span></td>
        <td class="text-right num">${x.root_count} 词根</td>
        <td class="text-right num text-muted">${esc(x.updated_at)}</td>
        <td style="text-align:right;"><button class="btn-sm btn-primary">打开词库 →</button></td>
      </tr>`).join("");

    const opts = (listingsIndex || []).map((x) =>
      `<option value="${esc(x.shop_label)}|${esc(x.parent_asin)}">${esc(x.shop_label)} ｜ ${esc(x.short_name)} ｜ ${esc(x.parent_asin)}</option>`
    ).join("");

    root.innerHTML = `
      <div class="card">
        <div class="card-title">
          <span>📚 灵犀 AI + 卖精MCP + Ecomtool 关键词与词根搭建中心</span>
          <span class="badge b-indigo">竞品AI抓取+人工确认 → 300词四黄分层 → 词根提前否定 → 文案埋词检测 → 3批广告架构</span>
        </div>
        <div class="grid-2-eq">
          <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:12px 14px;">
            <div style="font-weight:700;font-size:13px;margin-bottom:8px;">📦 为在售 154 款任意 Listing 搭建/维护词库</div>
            <div class="fb-row" style="margin-bottom:0;">
              <select class="fb-select" id="hubListingSel" style="flex:1;">${opts}</select>
              <button class="btn-sm btn-primary" onclick="window.KwLib.openSelectedListing()">进入单品词库 →</button>
            </div>
          </div>
          <div style="background:#f8faff;border:1px solid #c7d2fe;border-radius:10px;padding:12px 14px;">
            <div style="font-weight:700;font-size:13px;margin-bottom:8px;color:#312e81;">🆕 新品上架前预研词库（尚未建 Listing 也能先搭词库+埋词+定广告！）</div>
            <div class="fb-row" style="margin-bottom:0;">
              <select class="fb-select" id="hubNewShop" style="width:95px;">
                <option value="48-US">US站</option><option value="21-EU-DE">DE站</option>
                <option value="21-EU-UK">UK站</option><option value="21-EU-FR">FR站</option>
              </select>
              <input class="fb-input" id="hubNewCode" style="flex:1;" placeholder="新品项目代号（如 NEW_MOISSANITE_HOOP）" />
              <button class="btn-sm btn-primary" onclick="window.KwLib.openNewProject()">新建预研词库 →</button>
            </div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-title"><span>🗂️ 已沉淀产品词库档案（共 ${saved.length} 个 · 点击直接复盘、调词根、检测文案或导出 Excel）</span></div>
        <div class="tbl-wrap tbl-compact">
          <table>
            <thead><tr>
              <th>店铺 / 产品 / ASIN</th><th class="text-right">已锁竞品</th><th class="text-right">全量词数</th>
              <th class="text-right">四黄分层</th><th class="text-right">拆解词根</th><th class="text-right">最近更新</th><th></th>
            </tr></thead>
            <tbody>${savedCards || `<tr><td colspan="7"><div class="empty-state">尚未生成词库，请在上方任选一款产品或新建新品预研词库开始！</div></td></tr>`}</tbody>
          </table>
        </div>
      </div>
      <div id="hubStudioMount"></div>`;
  }

  window.KwLib = {
    mountForListing,
    renderHub,
    openHubItem(sh, pa) {
      if (window.openListingKey && document.querySelector(`.rail-item[data-key="${sh}|${pa}"]`)) {
        window.openListingKey(`${sh}|${pa}`, "kwlib");
      } else {
        mountForListing(sh, pa, "hubStudioMount");
        const el = document.getElementById("hubStudioMount");
        if (el) el.scrollIntoView({ behavior: "smooth" });
      }
    },
    openSelectedListing() {
      const val = (document.getElementById("hubListingSel") || {}).value || "";
      if (!val) return;
      const [sh, pa] = val.split("|");
      if (window.openListingKey) window.openListingKey(`${sh}|${pa}`, "kwlib");
    },
    openNewProject() {
      const sh = (document.getElementById("hubNewShop") || {}).value || "48-US";
      const code = ((document.getElementById("hubNewCode") || {}).value || "").trim().toUpperCase().replace(/[^A-Z0-9_-]/g, "_");
      if (!code) { toast("请输入新品项目代号"); return; }
      mountForListing(sh, code, "hubStudioMount");
    },
    setStage(st) { kwState.stage = st; renderKwLibInto(kwState._containerId); },
    setKwTier(t) { kwState.kwTierFilter = t; renderKwLibInto(kwState._containerId); },
    setKwSort(field) {
      if (field === "default") {
        kwState.kwSortBy = "default";
        kwState.kwSortDir = "desc";
      } else if (kwState.kwSortBy === field) {
        kwState.kwSortDir = kwState.kwSortDir === "desc" ? "asc" : "desc";
      } else {
        kwState.kwSortBy = field;
        kwState.kwSortDir = "desc";
      }
      renderKwLibInto(kwState._containerId);
    },
    setKwSearch(v) {
      kwState.kwSearch = v;
      renderKwLibInto(kwState._containerId);
      const inp = document.getElementById("kwSearchInput");
      if (inp) { inp.focus(); inp.setSelectionRange(inp.value.length, inp.value.length); }
    },
    setRootBucket(b) { kwState.rootBucketFilter = b; renderKwLibInto(kwState._containerId); },
    toggleComp(asin, checked) {
      if (!kwState.doc) return;
      const c = (kwState.doc.competitors || []).find((x) => x.asin === asin);
      if (c) c.selected = !!checked;
      renderKwLibInto(kwState._containerId);
    },
    setCompTier(asin, tier) {
      if (!kwState.doc) return;
      const c = (kwState.doc.competitors || []).find((x) => x.asin === asin);
      if (c) c.tier = tier;
      renderKwLibInto(kwState._containerId);
    },
    async discoverCompetitors() {
      const kws = ((document.getElementById("kwCoreInput") || {}).value || "").split(/[,，;；\n]+/).map((s) => s.trim()).filter(Boolean);
      const asins = ((document.getElementById("kwSeedAsins") || {}).value || "").split(/[,，;；\s\n]+/).map((s) => s.trim().toUpperCase()).filter(Boolean);
      const bsrMax = Number((document.getElementById("kwBsrMax") || {}).value || 100000);
      const incNew = !!((document.getElementById("kwIncNew") || {}).checked);
      kwState.loadingMsg = "正在通过 AI + 卖精MCP 三路抓取高相关竞品（BSR≤10万 + 高增长新品 + 站内关联）并计算 AI 匹配分...";
      renderKwLibInto(kwState._containerId);
      try {
        const res = await fetch("/api/kwlib/discover-competitors", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            shop_label: kwState.shop, parent_asin: kwState.asin,
            core_keywords: kws, seed_asins: asins, bsr_max: bsrMax, include_new_growth: incNew,
          }),
        });
        const j = await res.json();
        kwState.loadingMsg = "";
        if (!j.ok) { toast("❌ 抓竞品失败：" + j.error); renderKwLibInto(kwState._containerId); return; }
        kwState.doc = j.doc;
        toast(`✅ 已识别 ${j.doc.competitors.length} 个候选竞品（耗卖精 ${j.doc.last_charged_units || 0} 次），请人工复核勾选！`);
        renderKwLibInto(kwState._containerId);
      } catch (e) {
        kwState.loadingMsg = "";
        toast("❌ 网络错误：" + e.message);
        renderKwLibInto(kwState._containerId);
      }
    },
    async addManualAsins() {
      const raw = ((document.getElementById("kwManualAdd") || {}).value || "").trim();
      const asins = raw.split(/[,，;；\s\n]+/).map((s) => s.trim().toUpperCase()).filter(Boolean);
      if (!asins.length) { toast("请粘贴要补录的竞品 ASIN"); return; }
      kwState.loadingMsg = `正在从卖精MCP拉取人工补录竞品 (${asins.join(", ")}) 的售价/BSR/月销信息...`;
      renderKwLibInto(kwState._containerId);
      try {
        const res = await fetch("/api/kwlib/lookup-asins", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ shop_label: kwState.shop, parent_asin: kwState.asin, asins }),
        });
        const j = await res.json();
        kwState.loadingMsg = "";
        if (!j.ok) { toast("❌ 补录失败：" + j.error); renderKwLibInto(kwState._containerId); return; }
        kwState.doc = j.doc;
        toast(`✅ 已补录并勾选 ${j.added.length} 个竞品！`);
        renderKwLibInto(kwState._containerId);
      } catch (e) {
        kwState.loadingMsg = "";
        toast("❌ 网络错误：" + e.message);
        renderKwLibInto(kwState._containerId);
      }
    },
    async buildLibrary() {
      if (!kwState.doc) return;
      const sel = (kwState.doc.competitors || []).filter((c) => c.selected);
      if (sel.length < 2) { toast("请至少勾选 2 个高相关竞品（推荐 8–18 个）"); return; }
      if (sel.length > 20) { toast("单次批量反查最多支持 20 个竞品，请精简至 20 个以内"); return; }
      const tiers = {};
      sel.forEach((c) => { tiers[c.asin] = c.tier; });
      const pages = Number((document.getElementById("kwPagesSel") || {}).value || 3);
      kwState.loadingMsg = `正在用卖精MCP批量反查已确认的 ${sel.length} 个高相关竞品（${pages * 100}词全视野），计算 Ecomtool 四黄分层、词根拆解、埋词检测与3批广告架构...`;
      renderKwLibInto(kwState._containerId);
      try {
        const res = await fetch("/api/kwlib/build", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            shop_label: kwState.shop, parent_asin: kwState.asin,
            confirmed_asins: sel.map((c) => c.asin), competitor_tiers: tiers, pages,
          }),
        });
        const j = await res.json();
        kwState.loadingMsg = "";
        if (!j.ok) { toast("❌ 反查词库失败：" + j.error); renderKwLibInto(kwState._containerId); return; }
        kwState.doc = j.doc;
        kwState.stage = "keywords";
        toast(`✅ 词库构建完成！共 ${j.doc.keywords.length} 词（S四黄 ${j.doc.stats.tier_counts.S || 0} / A二阶 ${j.doc.stats.tier_counts.A || 0}），耗时 ${j.doc.build_sec}s`);
        renderKwLibInto(kwState._containerId);
      } catch (e) {
        kwState.loadingMsg = "";
        toast("❌ 网络错误：" + e.message);
        renderKwLibInto(kwState._containerId);
      }
    },
    async toggleRoot(rootWord, newStatus) {
      try {
        const res = await fetch("/api/kwlib/toggle-root", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ shop_label: kwState.shop, parent_asin: kwState.asin, root: rootWord, status: newStatus }),
        });
        const j = await res.json();
        if (!j.ok) { toast("❌ 更新失败：" + j.error); return; }
        kwState.doc = j.doc;
        toast(newStatus === "irrelevant" ? `🚫 词根「${rootWord}」已移入提前否定库并联动重算四黄词！` : `✅ 词根「${rootWord}」已恢复为高相关词根！`);
        renderKwLibInto(kwState._containerId);
      } catch (e) { toast("❌ 网络错误：" + e.message); }
    },
    async saveCopy() {
      const title = (document.getElementById("cpTitle") || {}).value || "";
      const bullets = (document.getElementById("cpBullets") || {}).value || "";
      const description = (document.getElementById("cpDesc") || {}).value || "";
      const search_terms = (document.getElementById("cpSt") || {}).value || "";
      try {
        const res = await fetch("/api/kwlib/save-copy", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ shop_label: kwState.shop, parent_asin: kwState.asin, title, bullets, description, search_terms }),
        });
        const j = await res.json();
        if (!j.ok) { toast("❌ 保存失败：" + j.error); return; }
        kwState.doc = j.doc;
        toast(`✅ 埋词检测已重算！高相关词根搜索量覆盖率：${j.doc.copy_blueprint.vol_coverage_pct}%`);
        renderKwLibInto(kwState._containerId);
      } catch (e) { toast("❌ 网络错误：" + e.message); }
    },
    applySuggestedSt() {
      if (!kwState.doc || !kwState.doc.copy_blueprint) return;
      const el = document.getElementById("cpSt");
      if (el) {
        const cur = el.value.trim();
        const sug = kwState.doc.copy_blueprint.st_missing_suggestion || "";
        el.value = cur ? `${cur} ${sug}` : sug;
        window.KwLib.saveCopy();
      }
    },
    async syncProfileNegs() {
      try {
        const res = await fetch("/api/kwlib/sync-profile-negatives", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ shop_label: kwState.shop, parent_asin: kwState.asin }),
        });
        const j = await res.json();
        if (!j.ok) { toast("❌ 同步失败：" + j.error); return; }
        toast(`✅ 已将 ${j.synced_neg_count} 个不相关否根 + 核心词/竞品同步写入单品档案${j.result && j.result.feishu_synced ? "(已同步飞书)" : ""}！`);
      } catch (e) { toast("❌ 网络错误：" + e.message); }
    },
  };
})();
