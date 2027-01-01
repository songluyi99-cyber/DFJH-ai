(function () {
  "use strict";

  const state = {
    overview: null,
    mode: "overview", // 'overview' | 'pending' | 'catalog' | 'listing'
    selectedKey: null,
    activeDetail: null,
    activeTab: "cards", // 'cards' | 'inventory' | 'supply' | 'ads' | 'market'
    windowPeriod: "7d", // '7d' | '14d' | '30d'
    editingProfile: false,
    showProactiveForm: false,
    openFeedbackCardIdx: null,
    openPendingCardKey: null,
    pendingFilters: { scope: "push_unhandled", prio: "", family: "" },
    filters: { q: "", owner: "", shop: "", quick: "all", sort: "sales" },
    detailCache: {},
  };

  function getWin(x, w) {
    const wk = w || state.windowPeriod || "7d";
    if (x && x.windows && x.windows[wk]) return x.windows[wk];
    return {
      units: (x && x.units_7d) || 0, sales: (x && x.sales_7d) || 0, sales_usd: (x && x.sales_usd) || 0,
      profit: (x && x.profit_7d) || 0, profit_usd: (x && x.profit_usd) || 0, profit_rate: (x && x.profit_rate_7d) || 0,
      ad_cost: (x && x.ad_cost_7d) || 0, ad_usd: (x && x.ad_cost_7d) || 0, tacos: (x && x.tacos_7d) || 0,
      cpa: (x && x.cpa_7d) || 0, cvr: (x && x.order_cvr_7d) || 0, nat_share: (x && x.nat_share_7d) || 0,
    };
  }

  function getWinDays(w) {
    const wk = w || state.windowPeriod || "7d";
    return wk === "30d" ? 30 : (wk === "14d" ? 14 : 7);
  }

  function getWinRangeText(w) {
    const m = (state.overview && state.overview.meta) || {};
    const wk = w || state.windowPeriod || "7d";
    const arr = wk === "30d" ? m.win_30d : (wk === "14d" ? m.win_14d : m.win_7d);
    return (arr && arr.length === 2) ? `${arr[0]} ~ ${arr[1]}` : "";
  }

  function renderWindowSwitcher(leftLabel, extraRight = "") {
    const w = state.windowPeriod;
    const rng = getWinRangeText(w);
    return `
      <div class="win-bar">
        <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
          <span style="font-size:12.5px;font-weight:700;color:#334155;">${leftLabel}</span>
          <div class="seg-group">
            <button class="seg-btn ${w === "7d" ? "active" : ""}" onclick="window.setWindowPeriod('7d')">近 7 天</button>
            <button class="seg-btn ${w === "14d" ? "active" : ""}" onclick="window.setWindowPeriod('14d')">近 14 天</button>
            <button class="seg-btn ${w === "30d" ? "active" : ""}" onclick="window.setWindowPeriod('30d')">近 30 天</button>
          </div>
          ${rng ? `<span class="badge b-slate num">统计窗口 ${esc(rng)}</span>` : ""}
        </div>
        ${extraRight ? `<div>${extraRight}</div>` : ""}
      </div>`;
  }

  const ACTION_TAG_PRESETS = [
    "降Bid/降预算", "加否词/词根否词", "机会词加投", "收紧/关Coupon",
    "价格调整", "停零库存广告", "提交组装/催货", "主图/文案优化", "清仓/驳回",
  ];

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  const fmtMoney = (v, sym = "$") => {
    const n = Number(v || 0);
    const sign = n < 0 ? "-" : "";
    return `${sign}${sym}${Math.abs(n).toLocaleString("en-US", { maximumFractionDigits: Math.abs(n) >= 100 ? 0 : 2 })}`;
  };
  const fmtInt = (v) => Number(v || 0).toLocaleString("en-US");

  // Smart structured formatter for action cards: turns dense evidence/action strings into clean scannable lines + copyable keyword chips
  function formatRichInline(raw) {
    let s = esc(raw || "");
    // 1. Protect & convert 「keyword / campaign」 into clickable copy pills FIRST so embedded 【自动】 never splits a campaign name
    const pills = [];
    s = s.replace(/「([^」]{1,64})」/g, (_m, kw) => {
      const safeArg = kw.replace(/\\/g, "\\\\").replace(/'/g, "\\'");
      const idx = pills.length;
      pills.push(`<span class="kw-pill" onclick="event.stopPropagation();window.copyText('${safeArg}')" title="点击复制：${kw}">${kw}</span>`);
      return `__KWP_${idx}__`;
    });
    // 2. Highlight standalone section tags 【...】 outside of 「...」
    s = s.replace(/【([^】]+)】/g, `<span class="sec-tag">【$1】</span>`);
    // 3. Highlight key risk numbers (0单, CVR 0.0%, negative deltas, negative money)
    s = s.replace(/(0单|CVR\s*0(?:\.0+)?%|-\$[\d.,]+|\$-[\d.,]+|-\d+位|退货\s*\d+(?:\.\d+)?%)/g, `<span class="hl-risk">$1</span>`);
    // 4. Restore clickable pills cleanly
    s = s.replace(/__KWP_(\d+)__/g, (_m, i) => pills[Number(i)] || "");
    return s;
  }

  function formatEvidenceHtml(raw) {
    const txt = String(raw || "").trim();
    if (!txt) return "";
    // Split top-level pipe-delimited sections (｜) cleanly
    const sections = txt.split(/\s*｜\s*/).filter(Boolean);
    const secHtmls = sections.map((sec) => {
      // Check for header + itemized list separated by `：`
      let head = "";
      let body = sec;
      const cIdx = sec.indexOf("：");
      if (cIdx > 0 && cIdx < 130) {
        const after = sec.slice(cIdx + 1).trim();
        const isItemized = after.includes("；")
          || after.startsWith("词根「")
          || after.startsWith("「")
          || /对标竞品|下滑词|强力新品|分版位|大词流量|核心竞品/.test(sec.slice(0, cIdx));
        if (isItemized && after.length > 0) {
          head = sec.slice(0, cIdx + 1).trim();
          body = after;
        }
      }

      // Determine list items inside body
      let items = [];
      if (body.includes("；")) {
        items = body.split(/\s*；\s*/).filter(Boolean);
      } else if (head && /对标竞品/.test(head) && body.includes("、")) {
        items = body.split(/\s*、\s*/).filter(Boolean);
      } else if (head && body) {
        items = [body];
      }

      if (items.length > 0) {
        const liHtml = items.map((it) => {
          // Separate inline word-root examples `, 例:` / `，例` onto a clean indented subline
          const exMatch = it.match(/[,，]\s*例\s*[:：]?\s*/);
          if (exMatch && exMatch.index > 0) {
            const mainPart = it.slice(0, exMatch.index).trim();
            let exPart = it.slice(exMatch.index + exMatch[0].length).trim();
            if (exPart.endsWith("))") && !mainPart.includes("((")) {
              exPart = exPart.slice(0, -1);
            }
            const exChunks = exPart.split(/\s*[・·]\s*/).filter(Boolean);
            return `<li><div>${formatRichInline(mainPart.endsWith(")") || mainPart.endsWith("）") ? mainPart : mainPart + ")")}</div><div class="ev-sub">↳ 例词：${exChunks.map((x) => formatRichInline(x)).join(" &nbsp;·&nbsp; ")}</div></li>`;
          }
          return `<li>${formatRichInline(it)}</li>`;
        }).join("");
        return `<div class="ev-sec">${head ? `<div class="ev-lead">${formatRichInline(head)}</div>` : ""}<ul class="ev-list">${liHtml}</ul></div>`;
      }

      // No semicolon list: still split long T+7/multi-sentence blocks gracefully on `；` or `，但`
      const softLines = sec.length > 95 ? sec.split(/(?<=。)|(?=，但\s*T\+7)|(?=（原反馈)/).filter((x) => x.trim()) : [sec];
      return `<div class="ev-sec">${softLines.map((ln) => `<div class="ev-lead">${formatRichInline(ln.trim())}</div>`).join("")}</div>`;
    });
    return `<div class="ev-block">${secHtmls.join("")}</div>`;
  }

  function formatActionHtml(raw) {
    const txt = String(raw || "").trim();
    if (!txt) return "";
    // Split multi-step actions cleanly on `→` or `；` (and preserve numbered ①②③)
    let steps = [];
    if (txt.includes("→")) {
      const parts = txt.split(/\s*→\s*/).filter(Boolean);
      parts.forEach((p, i) => {
        if (p.includes("；") && p.length > 60) {
          p.split(/\s*；\s*/).filter(Boolean).forEach((sub, j) => {
            steps.push((i === 0 && j === 0 ? "" : "↳ ") + sub);
          });
        } else {
          steps.push((i === 0 ? "" : "↳ ") + p);
        }
      });
    } else if (txt.includes("；")) {
      steps = txt.split(/\s*；\s*/).filter(Boolean).map((p, i) => (i === 0 ? p : "↳ " + p));
    } else {
      steps = [txt];
    }
    return `
      <div class="action-callout">
        <div class="acard-sec-lbl" style="color:inherit;opacity:0.85;margin-bottom:3px;">⚡ 单一执行动作</div>
        ${steps.map((st) => `<div class="act-step">${formatRichInline(st)}</div>`).join("")}
      </div>`;
  }

  function formatDeltaHtml(raw) {
    const txt = String(raw || "").trim();
    if (!txt) return "";
    const parts = txt.split(/\s*[｜|]\s*/).filter(Boolean);
    return parts.map((p) => `<span class="delta-line">• ${formatRichInline(p)}</span>`).join("");
  }
  const showToast = (msg) => {
    const t = $("toast");
    t.textContent = msg;
    t.classList.add("show");
    clearTimeout(t._tm);
    t._tm = setTimeout(() => t.classList.remove("show"), 2400);
  };

  window.copyText = (txt) => {
    if (navigator.clipboard) navigator.clipboard.writeText(txt).catch(() => {});
    showToast(`已复制：${txt}`);
  };

  const fmtThumb = (url, size = 42, cls = "rail-thumb", phCls = "rail-thumb-ph") => {
    const clean = (url || "").trim();
    const isOrbHost = clean.includes("sellfox-commodity-image-");
    if (!clean || isOrbHost) {
      return `<div class="${phCls}" style="width:${size}px;height:${size}px;">📦</div>`;
    }
    return `<img class="${cls}" style="width:${size}px;height:${size}px;" src="${esc(clean)}" referrerpolicy="no-referrer" loading="lazy" alt="" onerror="this.style.display='none';if(this.nextElementSibling)this.nextElementSibling.style.display='flex';" /><div class="${phCls}" style="width:${size}px;height:${size}px;display:none;">📦</div>`;
  };

  window.setCatalogSort = (sortKey) => {
    state.filters.sort = sortKey;
    const sel = $("sortSelect");
    if (sel) sel.value = sortKey;
    renderRail();
    if (state.mode === "catalog") renderCatalogTable();
  };

  function getFilteredListings() {
    if (!state.overview) return [];
    const { q, owner, shop, quick, sort } = state.filters;
    const ql = q.trim().toLowerCase();
    let arr = state.overview.listings_index.filter((x) => {
      if (owner && x.owner !== owner) return false;
      if (shop && x.shop_label !== shop) return false;
      if (quick === "p0" && x.p0_count <= 0) return false;
      if (quick === "bleed" && !x.is_bleed) return false;
      if (quick === "low_dos" && !x.is_low_dos) return false;
      if (quick === "opp" && !x.has_opp) return false;
      if (quick === "efn" && x.efn_mirrored_qty <= 0) return false;
      if (quick === "review" && !(x.has_bounce || x.worse_count > 0)) return false;
      if (quick === "clearance" && !x.is_clearance) return false;
      if (quick === "uncertain" && !x.owner_uncertain) return false;
      if (quick === "supply_action" && !x.has_supply_action) return false;
      if (ql) {
        const hay = `${x.parent_asin} ${x.hero_asin} ${x.short_name} ${x.live_title} ${x.shop_label} ${x.owner}`.toLowerCase();
        if (!hay.includes(ql)) return false;
      }
      return true;
    });

    arr = arr.slice();
    const wk = state.windowPeriod || "7d";
    if (sort === "sales") arr.sort((a, b) => getWin(b, wk).sales_usd - getWin(a, wk).sales_usd);
    else if (sort === "loss") arr.sort((a, b) => getWin(a, wk).profit_usd - getWin(b, wk).profit_usd);
    else if (sort === "profit") arr.sort((a, b) => getWin(b, wk).profit_usd - getWin(a, wk).profit_usd);
    else if (sort === "ad") arr.sort((a, b) => getWin(b, wk).ad_usd - getWin(a, wk).ad_usd);
    else if (sort === "cvr") arr.sort((a, b) => getWin(b, wk).cvr - getWin(a, wk).cvr);
    else if (sort === "dos") arr.sort((a, b) => (a.dos || 999) - (b.dos || 999));
    else if (sort === "cards") arr.sort((a, b) => (b.p0_count - a.p0_count) || (b.card_count - a.card_count));
    return arr;
  }

  function renderQuickPills() {
    // Dynamic counts scoped to currently selected owner + shop + search query!
    const allIdx = (state.overview && state.overview.listings_index) || [];
    const { q, owner, shop } = state.filters;
    const ql = q.trim().toLowerCase();
    const base = allIdx.filter((x) => {
      if (owner && x.owner !== owner) return false;
      if (shop && x.shop_label !== shop) return false;
      if (ql) {
        const hay = `${x.parent_asin} ${x.hero_asin} ${x.short_name} ${x.live_title} ${x.shop_label} ${x.owner}`.toLowerCase();
        if (!hay.includes(ql)) return false;
      }
      return true;
    });
    const qc = {
      all: base.length,
      p0: base.filter((x) => x.p0_count > 0).length,
      bleed: base.filter((x) => x.is_bleed).length,
      low_dos: base.filter((x) => x.is_low_dos).length,
      supply_action: base.filter((x) => x.has_supply_action).length,
      opp: base.filter((x) => x.has_opp).length,
      efn: base.filter((x) => x.efn_mirrored_qty > 0).length,
      review: base.filter((x) => x.has_bounce || x.worse_count > 0).length,
      clearance: base.filter((x) => x.is_clearance).length,
    };
    const defs = [
      ["all", `全部 ${qc.all}`],
      ["p0", `🔴P0 ${qc.p0}`],
      ["bleed", `🩸亏损 ${qc.bleed}`],
      ["low_dos", `📦临断 ${qc.low_dos}`],
      ["supply_action", `🏭组装/催货 ${qc.supply_action}`],
      ["opp", `🔎机会词 ${qc.opp}`],
      ["efn", `🇪🇺EFN ${qc.efn}`],
      ["review", `🔁回流 ${qc.review}`],
      ["clearance", `🏷️清仓 ${qc.clearance}`],
    ];
    $("quickPills").innerHTML = defs.map(([k, lbl]) =>
      `<button class="qpill ${state.filters.quick === k ? "active" : ""}" data-qk="${k}">${lbl}</button>`
    ).join("");
    $("quickPills").querySelectorAll(".qpill").forEach((btn) => {
      btn.onclick = () => {
        state.filters.quick = btn.dataset.qk;
        renderQuickPills();
        renderRail();
        if (state.mode === "catalog") renderCatalogTable();
        else if (state.mode === "pending") renderPendingQueue();
      };
    });
  }

  function renderRail() {
    const list = getFilteredListings();
    const wk = state.windowPeriod || "7d";
    const matchedKeys = new Set(list.map((x) => x.key));
    const allCards = (state.overview && state.overview.all_cards) || [];
    const matchedUnhandled = allCards.filter((c) => {
      if (c.wb_feedback) return false;
      if (state.filters.owner && c.owner !== state.filters.owner) return false;
      if (state.filters.shop && c.shop_label !== state.filters.shop) return false;
      if (c.listing_key) return matchedKeys.has(c.listing_key);
      return state.filters.quick === "all" && !state.filters.q.trim();
    });
    const matchedPushUnhandled = matchedUnhandled.filter((c) => c.queue === "主推送队列").length;
    $("railCountTxt").textContent = `命中 ${list.length} / ${state.overview.portfolio.total_listings} 款`;
    const bp = $("btnRailPending");
    if (bp) {
      bp.textContent = `🔥 未处理卡 ${matchedUnhandled.length}张 →`;
      bp.title = `查看当前筛选命中的 ${matchedUnhandled.length} 张未处理行动卡（含今日主推 ${matchedPushUnhandled} 张）`;
    }
    const totalPushPending = allCards.filter((c) => !c.wb_feedback && c.queue === "主推送队列" && (!state.filters.owner || c.owner === state.filters.owner)).length;
    const np = $("navPending");
    if (np) {
      np.textContent = `🔥 待办行动卡 (${totalPushPending})`;
    }

    $("railList").innerHTML = list.map((x) => {
      const wm = getWin(x, wk);
      const mCls = wm.profit_rate >= 10 ? "text-green" : (wm.profit_rate < 0 ? "text-red" : "text-amber");
      const active = state.mode === "listing" && state.selectedKey === x.key ? "active" : "";
      const imgHtml = fmtThumb(x.image_url, 42, "rail-thumb", "rail-thumb-ph");
      return `
        <div class="rail-item ${active}" data-key="${esc(x.key)}">
          ${imgHtml}
          <div class="rail-meta">
            <div class="rail-title" title="${esc(x.short_name)}">${esc(x.short_name)}</div>
            <div class="rail-sub">
              <span class="badge b-slate">${esc(x.shop_label)}</span>
              <span class="num">${esc(x.parent_asin)}</span>
              ${x.p0_count > 0 ? `<span class="badge b-red">P0×${x.p0_count}</span>` : ""}
              ${x.efn_mirrored_qty > 0 ? `<span class="badge b-amber">EFN</span>` : ""}
            </div>
            <div class="rail-bottom num">
              <span>${fmtMoney(wm.sales, x.sym)} · <span class="${mCls}">${wm.profit_rate}%</span></span>
              <span title="利润/库存/口碑三门">${x.gates.profit}${x.gates.inventory}${x.gates.reputation} <span class="text-muted">${x.dos >= 300 ? "300d+" : x.dos + "d"}</span></span>
            </div>
          </div>
        </div>
      `;
    }).join("") || `<div class="empty-state" style="margin:12px;">无匹配 Listing</div>`;

    $("railList").querySelectorAll(".rail-item").forEach((el) => {
      el.onclick = () => openListing(el.dataset.key);
    });
  }

  function updateNavActive() {
    $("navOverview").classList.toggle("active", state.mode === "overview");
    if ($("navPending")) $("navPending").classList.toggle("active", state.mode === "pending");
    $("navCatalog").classList.toggle("active", state.mode === "catalog");
    if ($("navKwLib")) $("navKwLib").classList.toggle("active", state.mode === "kwlib");
    const nl = $("navListing");
    if (state.selectedKey && state.activeDetail) {
      nl.style.display = "inline-flex";
      nl.textContent = `🔍 ${state.activeDetail.summary.shop_label} · ${state.activeDetail.summary.parent_asin}`;
      nl.classList.toggle("active", state.mode === "listing");
    } else {
      nl.style.display = "none";
    }
  }

  function renderKwLibHub() {
    state.mode = "kwlib";
    updateNavActive();
    renderRail();
    if (window.KwLib) {
      window.KwLib.renderHub("viewRoot", (state.overview && state.overview.listings_index) || []);
    }
  }

  function renderOverview() {
    state.mode = "overview";
    updateNavActive();
    renderRail();
    const { meta, portfolio: p, manager_brief: mb } = state.overview;
    const wk = state.windowPeriod || "7d";
    const wDays = getWinDays(wk);
    const pw = (p.windows && p.windows[wk]) || {
      total_units: p.total_units_7d, total_sales_usd: p.total_sales_usd_7d,
      total_profit_usd: p.total_profit_usd_7d, net_margin_pct: p.net_margin_pct,
      total_ad_usd: p.total_ad_usd_7d, tacos_pct: p.tacos_pct,
      owner_stats: p.owner_stats, shop_stats: p.shop_stats,
    };
    const ep = (mb && mb.exec_pulse) || {};
    const insps = (mb && mb.top3_inspirations) || [];
    const cashRisks = (mb && mb.top_cash_risks) || [];
    const clrCands = (mb && mb.clearance_candidates) || [];
    const allCards = state.overview.all_cards || [];

    const owners = ["林倩芬", "孙子琴", "黄柳怡", "肖雨(21EU)", "待认领(归属待确认)"].filter((o) => pw.owner_stats[o]);
    const ownerRows = owners.map((o) => {
      const s = pw.owner_stats[o];
      const margin = s.sales_usd > 0 ? ((s.profit_usd / s.sales_usd) * 100).toFixed(1) : "0.0";
      const mCls = Number(margin) >= 10 ? "text-green" : (Number(margin) < 0 ? "text-red" : "text-amber");
      const e = ep[o];
      const owUnhPush = allCards.filter((c) => !c.wb_feedback && c.owner === o && c.queue === "主推送队列").length;
      const owUnhAll = allCards.filter((c) => !c.wb_feedback && c.owner === o).length;
      const doneTxt = e ? `<span class="badge b-green">${e.today_done}已填</span> / <span class="badge b-red">${owUnhPush}主推未办</span>` : `<span class="badge b-red">${owUnhPush}未办</span>`;
      return `
        <tr>
          <td><strong>${esc(o)}</strong></td>
          <td class="text-right num">${s.count} 款</td>
          <td class="text-right num">${fmtMoney(s.sales_usd)}</td>
          <td class="text-right num ${s.profit_usd < 0 ? "text-red" : "text-green"}">${fmtMoney(s.profit_usd)}</td>
          <td class="text-right num ${mCls}">${margin}%</td>
          <td class="text-right num">${s.p0_asins > 0 ? `<span class="badge b-red">${s.p0_asins}款</span>` : `<span class="badge b-green">0</span>`}</td>
          <td>
            <div style="display:flex;align-items:center;gap:5px;flex-wrap:wrap;">
              ${doneTxt}
              <button class="btn-sm" style="padding:2px 7px;font-size:11px;" onclick="window.openOwnerPending('${esc(o)}')" title="打开该运营单独的未处理行动卡（主推${owUnhPush}/全池${owUnhAll}）">🔥 看TA未处理卡</button>
              <button class="btn-sm" style="padding:2px 7px;font-size:11px;" onclick="window.filterByOwner('${esc(o)}')">📋 名下品</button>
            </div>
          </td>
        </tr>`;
    }).join("");

    const shops = Object.entries(pw.shop_stats).sort((a, b) => b[1].sales_usd - a[1].sales_usd);
    const maxShopSales = Math.max(1, ...shops.map((x) => x[1].sales_usd));
    const shopBars = shops.map(([sh, s]) => {
      const pct = Math.max(4, Math.round((s.sales_usd / maxShopSales) * 100));
      const m = s.sales_usd > 0 ? ((s.profit_usd / s.sales_usd) * 100).toFixed(1) : "0.0";
      return `
        <div style="margin-bottom:8px;cursor:pointer;" onclick="window.filterByShop('${esc(sh)}')">
          <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:3px;">
            <span><strong>${esc(sh)}</strong> <span class="text-muted">(${s.count}款)</span></span>
            <span class="num">${fmtMoney(s.sales_usd)} · <span class="${Number(m) >= 10 ? "text-green" : Number(m) < 0 ? "text-red" : "text-amber"}">${m}%</span></span>
          </div>
          <div style="height:8px;background:#f1f5f9;border-radius:99px;overflow:hidden;">
            <div style="width:${pct}%;height:100%;background:${s.profit_usd >= 0 ? "#4f46e5" : "#dc2626"};border-radius:99px;"></div>
          </div>
        </div>`;
    }).join("");

    const inspHtml = insps.map((ins, i) => `
      <div class="insp-card">
        <div style="display:flex;align-items:center;gap:6px;">
          <span class="badge b-indigo">灵感 ${i + 1}</span>
          <span class="badge b-slate">${esc(ins.tag)}</span>
        </div>
        <div class="insp-title">${esc(ins.title)}</div>
        <div class="insp-txt"><strong>📌 依据：</strong>${esc(ins.evidence)}</div>
        <div class="insp-txt"><strong>🚀 方向：</strong>${esc(ins.proposal)}</div>
      </div>`).join("") || `<div class="empty-state">暂无今日灵感提案</div>`;

    const auditItems = (state.overview.recent_audit_log || []).slice(0, 8);
    const auditHtml = auditItems.map((a) => `
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;padding:7px 9px;border-bottom:1px solid #f1f5f9;cursor:pointer;"
           onclick="window.openListingKey('${esc(a.shop_label)}|${esc(a.parent_asin)}')">
        <div style="min-width:0;">
          <div style="display:flex;align-items:center;gap:5px;flex-wrap:wrap;">
            <span class="badge b-dark">${esc(a.operator)}</span>
            <span class="badge b-indigo">${esc(a.card_type)}</span>
            <span class="badge ${a.status === "❌ 驳回" ? "b-slate" : "b-green"}">${esc(a.status)}</span>
            <span class="num text-muted" style="font-size:11px;">${esc(a.shop_label)} · ${esc(a.parent_asin)}</span>
          </div>
          <div style="font-size:12px;color:#0f172a;margin-top:3px;">${esc(a.before_after ? a.before_after + "｜" : "")}${esc((a.feedback || "").slice(0, 72))}</div>
        </div>
        <div style="text-align:right;flex-shrink:0;">
          <div class="text-muted num" style="font-size:10.5px;">${esc((a.timestamp || "").slice(5, 16))}</div>
          <span class="badge ${a.feishu_synced ? "b-green" : "b-amber"}" style="font-size:10px;">${a.feishu_synced ? "已同步飞书" : "本地留痕"}</span>
        </div>
      </div>`).join("") || `<div class="empty-state" style="padding:16px;">暂无中台直填记录（在任意单品 360° 行动卡或档案中提交后立即呈现）</div>`;

    const riskHtml = cashRisks.map((r) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 10px;border:1px solid #fecaca;background:#fffafa;border-radius:8px;margin-bottom:6px;cursor:pointer;"
           onclick="window.openListingKey('${esc(r.shop_label)}|${esc(r.parent_asin)}')">
        <div>
          <span class="badge b-red">${esc(r.kind)}</span>
          <span class="badge b-slate">${esc(r.shop_label)}</span>
          <strong>${esc(r.parent_asin)}</strong> · ${esc(r.short_name)}
          <div class="text-muted" style="font-size:11.5px;margin-top:2px;">${esc(r.detail)}</div>
        </div>
        <span class="badge b-indigo">${esc(r.owner)} →</span>
      </div>`).join("") || `<div class="empty-state">当前无高危大单品临断/大额周亏红灯</div>`;

    const unhandledTotal = allCards.filter((c) => !c.wb_feedback).length;
    const unhandledPush = allCards.filter((c) => !c.wb_feedback && c.queue === "主推送队列").length;
    $("viewRoot").innerHTML = `
      ${renderWindowSwitcher("📅 全盘经营统计周期：", `<button class="btn-sm btn-primary" onclick="window.openOwnerPending('')">🔥 进入分人未处理行动卡队列（主推 ${unhandledPush} 张）→</button>`)}
      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">全 8 店近 ${wk} 销售额 (USD折算)</div>
          <div class="kpi-value num">${fmtMoney(pw.total_sales_usd)}</div>
          <div class="kpi-sub num">总销量 ${fmtInt(pw.total_units)} 件 · 日均 ${fmtMoney(pw.total_sales_usd / wDays)}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">全 8 店近 ${wk} 净利润</div>
          <div class="kpi-value num ${pw.total_profit_usd >= 0 ? "text-green" : "text-red"}">${fmtMoney(pw.total_profit_usd)}</div>
          <div class="kpi-sub num">整体净利率 <strong>${pw.net_margin_pct}%</strong>（健康线 ≥10%）</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">近 ${wk} 总广告花费</div>
          <div class="kpi-value num">${fmtMoney(pw.total_ad_usd)}</div>
          <div class="kpi-sub num">全盘 TACOS <strong>${pw.tacos_pct}%</strong></div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">动态纳管活跃父体</div>
          <div class="kpi-value num">${p.total_listings} <span style="font-size:13px;font-weight:500;color:#64748b;">款</span></div>
          <div class="kpi-sub">含 P0 告警 <strong class="text-red">${p.quick_counts.p0 || 0}</strong> 款 · EFN假镜像 <strong>${p.quick_counts.efn || 0}</strong> 款</div>
        </div>
        <div class="kpi-card" style="cursor:pointer;" onclick="window.openOwnerPending('')">
          <div class="kpi-label">当前未处理行动卡</div>
          <div class="kpi-value num text-red">${unhandledPush} <span style="font-size:13px;font-weight:500;color:#64748b;">主推 / ${unhandledTotal}池</span></div>
          <div class="kpi-sub">点击按人查看与直填 · 静默跳过 ${p.silenced_cards} 张</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">待主管拍板事项</div>
          <div class="kpi-value num">${(mb.uncertain_owners || []).length + clrCands.length} <span style="font-size:13px;font-weight:500;color:#64748b;">项</span></div>
          <div class="kpi-sub">待认领 ${(mb.uncertain_owners || []).length} 款 · 疑似清仓待打标 ${clrCands.length} 款</div>
        </div>
      </div>

      <div class="grid-2">
        <div>
          <div class="card">
            <div class="card-title">
              <span>👥 团队近 ${wk} 经营大盘与个人未处理行动卡入口</span>
              <span class="badge b-slate">${esc(getWinRangeText(wk))}</span>
            </div>
            <div class="tbl-wrap tbl-compact">
              <table>
                <thead><tr><th>责任运营</th><th class="text-right">在管</th><th class="text-right">${wk}销售额</th><th class="text-right">${wk}净利</th><th class="text-right">净利率</th><th class="text-right">P0款</th><th>今日待办 / 个人队列</th></tr></thead>
                <tbody>${ownerRows}</tbody>
              </table>
            </div>
          </div>

          <div class="card">
            <div class="card-title"><span>💰 全盘大单品资金/断货红灯（点击直达单品 360°）</span></div>
            ${riskHtml}
          </div>

          <div class="card">
            <div class="card-title"><span>🌍 8 站点近 ${wk} 销售与净利分布（点击筛选站点）</span></div>
            ${shopBars}
          </div>
        </div>

        <div>
          <div class="card">
            <div class="card-title">
              <span>📝 团队中台调整动作实时留痕（最新 ${auditItems.length} 条 · 自动同步飞书）</span>
              <span class="badge b-green">单品操作即留痕</span>
            </div>
            ${auditHtml}
          </div>

          <div class="card">
            <div class="card-title">
              <span>💡 今日 3 个高价值中台灵感（基于实盘 + 运营反馈）</span>
              <span class="badge b-indigo">v4.1 引擎</span>
            </div>
            ${inspHtml}
          </div>

          <div class="card">
            <div class="card-title">
              <span>🏷️ 疑似清库存/停推待打标（${clrCands.length} 款）</span>
              <a class="btn-sm" href="${esc(meta.feishu_urls.profile_table)}" target="_blank">去飞书档案一键打标 ↗</a>
            </div>
            ${clrCands.slice(0, 6).map((c) => `
              <div style="display:flex;justify-content:space-between;align-items:center;padding:7px 9px;border-bottom:1px solid #f1f5f9;cursor:pointer;"
                   onclick="window.openListingKey('${esc(c.shop_label)}|${esc(c.parent_asin)}')">
                <div>
                  <span class="badge b-slate">${esc(c.shop_label)}</span>
                  <strong>${esc(c.parent_asin)}</strong> · ${esc(c.product_name)}
                  <div class="text-muted" style="font-size:11.5px;">${esc(c.reason)}</div>
                </div>
                <span class="badge b-amber">${esc(c.owner)}</span>
              </div>`).join("") || `<div class="empty-state">无待确认清仓品</div>`}
          </div>
        </div>
      </div>
    `;
  }

  function renderPendingQueue() {
    state.mode = "pending";
    updateNavActive();
    renderRail();

    const allCards = (state.overview && state.overview.all_cards) || [];
    const matchedListings = getFilteredListings();
    const matchedKeys = new Set(matchedListings.map((x) => x.key));
    const { q, owner, shop, quick } = state.filters;
    const pf = state.pendingFilters;

    // Owner counts across all unhandled cards (ignoring current owner filter so user can switch owners cleanly)
    const ownerList = ["", "林倩芬", "孙子琴", "黄柳怡", "肖雨(21EU)", "待认领(归属待确认)"];
    const baseByShopQuick = (c) => {
      if (shop && c.shop_label !== shop) return false;
      if (quick !== "all") {
        if (quick === "p0" && c.priority !== "🔴 P0") return false;
        if (quick === "bleed" && !c.is_bleed) return false;
        if (quick === "low_dos" && !c.is_low_dos) return false;
        if (quick === "supply_action" && !c.has_supply_action) return false;
        if (quick === "opp" && !String(c.card_type || "").startsWith("机会词")) return false;
        if (quick === "efn" && !(c.efn_mirrored_qty > 0)) return false;
        if (quick === "review" && !(c.has_bounce || c.worse_count > 0)) return false;
        if (quick === "clearance" && !c.is_clearance) return false;
      }
      if (q.trim()) {
        const ql = q.trim().toLowerCase();
        const hay = `${c.parent_asin} ${c.short_name} ${c.shop_label} ${c.card_type} ${c.target_object} ${c.trigger_evidence}`.toLowerCase();
        if (!hay.includes(ql)) return false;
      }
      return true;
    };

    const ownerPillsHtml = ownerList.map((ow) => {
      const subset = allCards.filter((c) => baseByShopQuick(c) && (!ow || c.owner === ow));
      const unhPush = subset.filter((c) => !c.wb_feedback && c.queue === "主推送队列").length;
      const unhAll = subset.filter((c) => !c.wb_feedback).length;
      const doneN = subset.filter((c) => !!c.wb_feedback).length;
      if (ow === "待认领(归属待确认)" && unhAll === 0 && owner !== ow) return "";
      const lbl = ow || "全部运营";
      return `
        <button class="owner-pill ${owner === ow ? "active" : ""}" onclick="window.selectPendingOwner('${esc(ow)}')">
          <span>${esc(lbl)}</span>
          <span class="badge b-red">主推 ${unhPush}</span>
          <span class="badge b-slate">全未办 ${unhAll}${doneN > 0 ? " · 已办" + doneN : ""}</span>
        </button>`;
    }).join("");

    // Cards matching owner + shop + quick + q
    const scopedByOwner = allCards.filter((c) => baseByShopQuick(c) && (!owner || c.owner === owner));
    const cntPushUnh = scopedByOwner.filter((c) => !c.wb_feedback && c.queue === "主推送队列").length;
    const cntAllUnh = scopedByOwner.filter((c) => !c.wb_feedback).length;
    const cntDone = scopedByOwner.filter((c) => !!c.wb_feedback).length;

    const afterScope = scopedByOwner.filter((c) => {
      if (pf.scope === "push_unhandled") return !c.wb_feedback && c.queue === "主推送队列";
      if (pf.scope === "all_unhandled") return !c.wb_feedback;
      if (pf.scope === "done") return !!c.wb_feedback;
      return true;
    });

    // Dynamic family counts inside current scope
    const famCounts = {};
    afterScope.forEach((c) => {
      const f = c.card_family || "其他";
      famCounts[f] = (famCounts[f] || 0) + 1;
    });
    const famEntries = Object.entries(famCounts).sort((a, b) => b[1] - a[1]);

    const finalCards = afterScope.filter((c) => {
      if (pf.prio && c.priority !== pf.prio) return false;
      if (pf.family && (c.card_family || "其他") !== pf.family) return false;
      return true;
    });

    const activeLeftBadges = [];
    if (shop) activeLeftBadges.push(`站点: ${shop}`);
    if (quick !== "all") activeLeftBadges.push(`风险胶囊: ${quick}`);
    if (q.trim()) activeLeftBadges.push(`关键词: "${q.trim()}"`);

    const cardsHtml = finalCards.slice(0, 80).map((c) => {
      const pCls = c.priority === "🔴 P0" ? "p0" : (c.priority === "🟡 P1" ? "p1" : "p2");
      const bCls = c.priority === "🔴 P0" ? "b-red" : (c.priority === "🟡 P1" ? "b-amber" : "b-green");
      const cKey = c.silence_key || `${c.shop_label}|${c.parent_asin}|${c.card_type}|${c.card_id}`;
      const safeId = cKey.replace(/[^a-zA-Z0-9_]/g, "_");
      const wfb = c.wb_feedback;
      const formOpen = state.openPendingCardKey === cKey;
      const defOp = c.owner && ["林倩芬", "孙子琴", "黄柳怡", "肖雨(21EU)"].includes(c.owner) ? c.owner : "林倩芬";

      let fbBlock = "";
      if (wfb && !formOpen) {
        const isRej = wfb.status === "❌ 驳回";
        fbBlock = `
          <div class="fb-done ${isRej ? "rej" : ""}">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;">
              <div>
                <strong>${esc(wfb.status)}</strong> · ${esc(wfb.operator)} · <span class="num">${esc((wfb.timestamp || "").slice(5, 16))}</span>
                ${(wfb.action_tags || []).map((t) => `<span class="badge b-indigo">${esc(t)}</span>`).join(" ")}
                <span class="badge ${wfb.feishu_synced ? "b-green" : "b-amber"}">${wfb.feishu_synced ? "已同步飞书" : "本地已存"}</span>
              </div>
              <button class="btn-sm" onclick="window.togglePendingFbForm(${JSON.stringify(cKey).replace(/"/g, "&quot;")})">✏️ 修改</button>
            </div>
            <div style="margin-top:4px;color:#0f172a;">${wfb.before_after ? `<strong>调前→调后：</strong>${esc(wfb.before_after)} ｜ ` : ""}${esc(wfb.feedback)}</div>
          </div>`;
      } else if (formOpen) {
        const prevTags = new Set((wfb && wfb.action_tags) || []);
        fbBlock = `
          <div class="fb-box">
            <div class="fb-row">
              <select class="fb-select" id="pfbStatus_${safeId}">
                <option value="✅ 已执行" ${(!wfb || wfb.status === "✅ 已执行") ? "selected" : ""}>✅ 已执行</option>
                <option value="🔧 微调执行" ${(wfb && wfb.status === "🔧 微调执行") ? "selected" : ""}>🔧 微调执行</option>
                <option value="❌ 驳回" ${(wfb && wfb.status === "❌ 驳回") ? "selected" : ""}>❌ 驳回</option>
              </select>
              <select class="fb-select" id="pfbOp_${safeId}">
                <option value="林倩芬" ${((wfb ? wfb.operator : defOp) === "林倩芬") ? "selected" : ""}>林倩芬</option>
                <option value="孙子琴" ${((wfb ? wfb.operator : defOp) === "孙子琴") ? "selected" : ""}>孙子琴</option>
                <option value="黄柳怡" ${((wfb ? wfb.operator : defOp) === "黄柳怡") ? "selected" : ""}>黄柳怡</option>
                <option value="肖雨(21EU)" ${((wfb ? wfb.operator : defOp) === "肖雨(21EU)") ? "selected" : ""}>肖雨(21EU)</option>
                <option value="宋萧帆" ${((wfb ? wfb.operator : defOp) === "宋萧帆") ? "selected" : ""}>宋萧帆</option>
              </select>
              <input class="fb-input" id="pfbBA_${safeId}" style="flex:1;min-width:200px;" placeholder="调前→调后参数（如 Coupon 20%→10% / Bid $1.1→$0.8 / 否词3个）" value="${esc((wfb && wfb.before_after) || "")}" />
            </div>
            <div class="fb-row" id="pfbTags_${safeId}">
              <span class="text-muted" style="font-size:11px;">动作标签：</span>
              ${ACTION_TAG_PRESETS.map((t) => `<span class="tag-chip ${prevTags.has(t) ? "on" : ""}" onclick="this.classList.toggle('on')">${esc(t)}</span>`).join("")}
            </div>
            <div class="fb-row" style="margin-bottom:0;">
              <input class="fb-input" id="pfbTxt_${safeId}" style="flex:1;" placeholder="详细执行说明或驳回理由（≥4字，提交后自动同步飞书并从待办移除）" value="${esc((wfb && wfb.feedback) || "")}" />
              <button class="btn-sm btn-primary" id="pfbSub_${safeId}" onclick="window.submitPendingCardFb(${JSON.stringify(cKey).replace(/"/g, "&quot;")}, '${safeId}')">💾 提交并同步飞书</button>
              <button class="btn-sm" onclick="window.togglePendingFbForm(null)">取消</button>
            </div>
          </div>`;
      } else {
        fbBlock = `
          <div style="margin-top:9px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
            ${c.listing_key ? `<button class="btn-sm" onclick="window.openListingKey('${esc(c.listing_key)}')">🔍 打开该单品 360° 全景分析 →</button>` : `<span></span>`}
            <button class="btn-sm btn-primary" onclick="window.togglePendingFbForm(${JSON.stringify(cKey).replace(/"/g, "&quot;")})">✏️ 直接填写执行动作 &amp; 反馈（同步飞书）</button>
          </div>`;
      }

      return `
        <div class="acard ${pCls}">
          <div class="acard-head">
            <div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap;">
              ${fmtThumb(c.image_url, 28, "rail-thumb", "rail-thumb-ph")}
              <span class="badge b-dark">${esc(c.shop_label)}</span>
              ${c.listing_key
                ? `<strong style="cursor:pointer;color:#312e81;text-decoration:underline;" onclick="window.openListingKey('${esc(c.listing_key)}')">${esc(c.short_name)} (${esc(c.parent_asin)})</strong>`
                : `<strong>${esc(c.short_name)} (${esc(c.parent_asin)})</strong>`}
              <span class="badge b-slate">${esc(c.owner)}</span>
              <span class="badge ${bCls}">${esc(c.priority)}</span>
              <span class="badge b-indigo">${esc(c.card_type)}</span>
              <span class="badge ${c.queue === "主推送队列" ? "b-red" : "b-slate"}">${c.queue === "主推送队列" ? "🔥 今日主推" : "📦 待办池"}</span>
            </div>
            <span class="text-muted num" style="font-size:11.5px;">预估周影响 ${fmtMoney(c.est_impact_usd)}</span>
          </div>
          <div class="acard-body">
            <div class="acard-sec">
              <div class="acard-sec-lbl">🎯 精确对象</div>
              <div class="acard-obj">${formatRichInline(c.target_object)}</div>
            </div>
            <div class="acard-sec">
              <div class="acard-sec-lbl">📌 触发证据（点击蓝色词签可直接复制）</div>
              ${formatEvidenceHtml(c.trigger_evidence)}
            </div>
            <div class="acard-sec">${formatActionHtml(c.single_action)}</div>
            <div class="acard-sec"><div class="kpi-bar"><strong>🎯 验证目标：</strong>${formatRichInline(c.verify_kpi)}</div></div>
            ${fbBlock}
          </div>
        </div>`;
    }).join("") || `<div class="empty-state">🎉 当前筛选条件下没有待处理行动卡！（可切换「全部未处理(含待办池)」或重置筛选条件）</div>`;

    $("viewRoot").innerHTML = `
      <div class="card" style="margin-bottom:14px;">
        <div class="card-title">
          <span>🔥 分人未处理行动卡工作队列（按责任运营独立查看 · 直填动作自动同步飞书）</span>
          <span class="badge b-green">当前显示 ${finalCards.length} 张${finalCards.length > 80 ? "（前80张）" : ""}</span>
        </div>
        <div class="owner-pill-bar">${ownerPillsHtml}</div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:10px;">
          <div class="seg-group">
            <button class="seg-btn ${pf.scope === "push_unhandled" ? "active" : ""}" onclick="window.setPendingFilter('scope','push_unhandled')">🔥 今日主推未处理 (${cntPushUnh})</button>
            <button class="seg-btn ${pf.scope === "all_unhandled" ? "active" : ""}" onclick="window.setPendingFilter('scope','all_unhandled')">📋 全部未处理含待办池 (${cntAllUnh})</button>
            <button class="seg-btn ${pf.scope === "done" ? "active" : ""}" onclick="window.setPendingFilter('scope','done')">✅ 本日中台已处理 (${cntDone})</button>
          </div>
          <div style="display:flex;align-items:center;gap:5px;flex-wrap:wrap;">
            <button class="qpill ${!pf.prio ? "active" : ""}" onclick="window.setPendingFilter('prio','')">全部优先级</button>
            <button class="qpill ${pf.prio === "🔴 P0" ? "active" : ""}" onclick="window.setPendingFilter('prio','🔴 P0')">🔴 P0</button>
            <button class="qpill ${pf.prio === "🟡 P1" ? "active" : ""}" onclick="window.setPendingFilter('prio','🟡 P1')">🟡 P1</button>
            <button class="qpill ${pf.prio === "🟢 P2" ? "active" : ""}" onclick="window.setPendingFilter('prio','🟢 P2')">🟢 P2</button>
          </div>
        </div>
        <div class="quick-pills" style="margin-top:0;">
          <button class="qpill ${!pf.family ? "active" : ""}" onclick="window.setPendingFilter('family','')">全部类型 (${afterScope.length})</button>
          ${famEntries.map(([fam, cnt]) =>
            `<button class="qpill ${pf.family === fam ? "active" : ""}" onclick="window.setPendingFilter('family',${JSON.stringify(fam).replace(/"/g, "&quot;")})">${esc(fam)} ${cnt}</button>`
          ).join("")}
        </div>
        ${activeLeftBadges.length ? `
          <div style="margin-top:9px;padding:6px 10px;border-radius:7px;background:#eef2ff;border:1px solid #c7d2fe;display:flex;justify-content:space-between;align-items:center;font-size:12px;">
            <span>🔍 已联动左侧筛选：<strong>${esc(activeLeftBadges.join(" · "))}</strong></span>
            <button class="btn-sm" onclick="window.clearSideFilters()">清除站点/风险筛选</button>
          </div>` : ""}
      </div>
      <div>${cardsHtml}</div>`;
  }

  function renderCatalogTable() {
    state.mode = "catalog";
    updateNavActive();
    const wk = state.windowPeriod || "7d";
    const list = getFilteredListings();
    const rows = list.map((x) => {
      const wm = getWin(x, wk);
      const mCls = wm.profit_rate >= 10 ? "text-green" : (wm.profit_rate < 0 ? "text-red" : "text-amber");
      const dosCls = x.dos < 15 && x.units_7d >= 3 ? "text-red" : (x.dos > 120 ? "text-amber" : "");
      return `
        <tr class="clickable" onclick="window.openListingKey('${esc(x.key)}')">
          <td>
            <div style="display:flex;align-items:center;gap:7px;">
              ${fmtThumb(x.image_url, 32, "rail-thumb", "rail-thumb-ph")}
              <div style="min-width:0;">
                <div style="font-weight:600;max-width:175px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(x.short_name)}</div>
                <div class="text-muted num" style="font-size:10.5px;">${esc(x.shop_label)} · ${esc(x.parent_asin)}</div>
              </div>
            </div>
          </td>
          <td><span class="badge b-slate">${esc(x.owner)}</span><div class="text-muted" style="font-size:10.5px;margin-top:2px;">${esc(x.mission_stage)}</div></td>
          <td class="text-right num"><strong>${fmtMoney(wm.sales, x.sym)}</strong><div class="text-muted" style="font-size:10.5px;">${wm.units}件</div></td>
          <td class="text-right num ${mCls}"><strong>${fmtMoney(wm.profit, x.sym)}</strong><div style="font-size:10.5px;">${wm.profit_rate}%</div></td>
          <td class="text-right num">${fmtMoney(wm.ad_cost, x.sym)}<div class="text-muted" style="font-size:10.5px;">TACOS ${wm.tacos}%</div></td>
          <td class="text-right num">${wm.cvr}%<div class="text-muted" style="font-size:10.5px;">自然${wm.nat_share}%</div></td>
          <td class="text-right num ${dosCls}"><strong>${x.avail}</strong>(${x.dos >= 300 ? "300d+" : x.dos + "d"})<div class="text-muted" style="font-size:10.5px;">转${x.fc_transfer}/途${x.in_transit}</div></td>
          <td class="text-right num">${x.rating_curr > 0 ? x.rating_curr + "★" : "—"}<div class="text-muted" style="font-size:10.5px;">退${x.ret_rate_30d}%</div></td>
          <td>${x.gates.profit}${x.gates.inventory}${x.gates.reputation}</td>
          <td class="text-right num">
            ${x.p0_count > 0 ? `<span class="badge b-red">P0×${x.p0_count}</span>` : ""}
            <span class="badge b-indigo">${x.card_count}卡</span>
            <div class="text-muted" style="font-size:10.5px;margin-top:2px;">历${x.history_count}</div>
          </td>
        </tr>`;
    }).join("");

    const curSort = state.filters.sort;
    const thSort = (key, label, cls = "text-right") => {
      const active = curSort === key || (key === "profit" && curSort === "loss");
      const nextKey = (key === "profit" && curSort === "profit") ? "loss" : key;
      const arrow = curSort === "loss" && key === "profit" ? " ↑" : (active ? " ↓" : " ↕");
      return `<th class="${cls} th-sort ${active ? "active" : ""}" onclick="window.setCatalogSort('${nextKey}')" title="点击按此列排序">${label}${arrow}</th>`;
    };

    $("viewRoot").innerHTML = `
      ${renderWindowSwitcher(`📋 经营总表统计周期（命中 ${list.length} 款）：`, `<button class="btn-sm" onclick="window.openPendingFromRail()">🔥 查看这 ${list.length} 款的未处理行动卡 →</button>`)}
      <div class="card">
        <div class="card-title">
          <span>📋 灵犀 8 店全量活跃 Listing 经营总表（近 ${wk} · 点击列头排序 · 点击行进 360° 看板）</span>
          <span class="badge b-slate">已接左侧搜索与过滤</span>
        </div>
        <div class="tbl-wrap tbl-compact">
          <table>
            <thead><tr>
              <th>产品 / ASIN</th><th>运营/阶段</th>${thSort("sales", `${wk}销售`)}${thSort("profit", `${wk}净利/率`)}
              ${thSort("ad", "广告/TACOS")}${thSort("cvr", "CVR/自然")}${thSort("dos", "可售(DoS)")}
              <th class="text-right">评分/退货</th><th>三门</th>${thSort("cards", "行动卡")}
            </tr></thead>
            <tbody>${rows || `<tr><td colspan="10"><div class="empty-state">无匹配产品</div></td></tr>`}</tbody>
          </table>
        </div>
      </div>`;
  }

  function buildSvgLineChart(series, key, label, color, opts = {}) {
    if (!series || series.length < 2) {
      return `<div class="empty-state" style="padding:18px;">历史快照不足 2 天（动态新纳管品次日起自动累积趋势曲线）</div>`;
    }
    const W = 540, H = 138, PL = 42, PR = 14, PT = 16, PB = 24;
    const vals = series.map((d) => Number(d[key] || 0));
    let mn = Math.min(...vals);
    let mx = Math.max(...vals);
    if (opts.refLine != null) { mn = Math.min(mn, opts.refLine); mx = Math.max(mx, opts.refLine); }
    if (mx === mn) { mx += 1; mn -= 1; }
    const pad = (mx - mn) * 0.14;
    mn -= pad; mx += pad;
    if (opts.minZero && mn < 0) mn = 0;
    const xPos = (i) => PL + (i / (series.length - 1)) * (W - PL - PR);
    const yPos = (v) => PT + (1 - (v - mn) / (mx - mn)) * (H - PT - PB);
    const fmtTick = (v) => {
      if (opts.isMoney) {
        const av = Math.abs(v);
        if (av >= 1000) return `${opts.prefix || ""}${(v / 1000).toFixed(av >= 10000 ? 0 : 1)}k`;
        return `${opts.prefix || ""}${Math.round(v)}`;
      }
      return `${Math.round(v)}${opts.unit || ""}`;
    };

    const pts = series.map((d, i) => `${xPos(i).toFixed(1)},${yPos(Number(d[key] || 0)).toFixed(1)}`).join(" ");
    const areaPts = `${xPos(0).toFixed(1)},${(H - PB).toFixed(1)} ${pts} ${xPos(series.length - 1).toFixed(1)},${(H - PB).toFixed(1)}`;
    const refSvg = opts.refLine != null
      ? `<line x1="${PL}" y1="${yPos(opts.refLine).toFixed(1)}" x2="${W - PR}" y2="${yPos(opts.refLine).toFixed(1)}" stroke="${opts.refColor || "#059669"}" stroke-dasharray="4 3" stroke-width="1.2" />
         <text x="${W - PR - 2}" y="${(yPos(opts.refLine) - 3).toFixed(1)}" text-anchor="end" font-size="10" fill="${opts.refColor || "#059669"}">${opts.refLabel || ""}</text>`
      : "";
    const dots = series.map((d, i) => {
      const cx = xPos(i).toFixed(1), cy = yPos(Number(d[key] || 0)).toFixed(1);
      return `<circle cx="${cx}" cy="${cy}" r="3.2" fill="${color}" stroke="#fff" stroke-width="1.5"><title>${d.date}: ${d[key]}${opts.unit || ""}</title></circle>`;
    }).join("");
    const xLabels = series.map((d, i) => {
      if (series.length > 7 && i !== 0 && i !== series.length - 1 && i % 2 !== 0) return "";
      return `<text x="${xPos(i).toFixed(1)}" y="${H - 6}" text-anchor="middle" font-size="10" fill="#64748b">${d.date.slice(5)}</text>`;
    }).join("");
    const lastV = vals[vals.length - 1];
    const lastTxt = opts.isMoney ? fmtMoney(lastV, opts.prefix || "$") : `${opts.prefix || ""}${lastV}${opts.unit || ""}`;
    return `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
        <span style="font-size:12px;font-weight:700;color:#334155;">${esc(label)}</span>
        <span class="num" style="font-size:12.5px;font-weight:700;color:${color};">最新：${lastTxt}</span>
      </div>
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:135px;display:block;">
        <line x1="${PL}" y1="${PT}" x2="${PL}" y2="${H - PB}" stroke="#e2e8f0" />
        <line x1="${PL}" y1="${H - PB}" x2="${W - PR}" y2="${H - PB}" stroke="#e2e8f0" />
        <text x="${PL - 5}" y="${PT + 4}" text-anchor="end" font-size="10" fill="#94a3b8">${fmtTick(mx)}</text>
        <text x="${PL - 5}" y="${H - PB}" text-anchor="end" font-size="10" fill="#94a3b8">${fmtTick(mn)}</text>
        ${refSvg}
        <polygon points="${areaPts}" fill="${color}" fill-opacity="0.09" />
        <polyline points="${pts}" fill="none" stroke="${color}" stroke-width="2.2" stroke-linejoin="round" />
        ${dots}
        ${xLabels}
      </svg>`;
  }

  function renderListingDetail() {
    const d = state.activeDetail;
    if (!d) return;
    state.mode = "listing";
    updateNavActive();
    renderRail();

    const s = d.summary;
    const sym = s.sym;
    const furls = state.overview.meta.feishu_urls;
    const wk = state.windowPeriod || "7d";
    const wDays = getWinDays(wk);
    const wm = getWin(s, wk);
    const w7 = getWin(s, "7d"), w14 = getWin(s, "14d"), w30 = getWin(s, "30d");
    const mCls = wm.profit_rate >= 10 ? "text-green" : (wm.profit_rate < 0 ? "text-red" : "text-amber");
    const uDelta = (wk === "7d" && s.units_prev7d > 0) ? Math.round(((s.units_7d - s.units_prev7d) / s.units_prev7d) * 100) : null;
    const dailyPace30 = w30.units > 0 ? (w30.units / 30.0) : 0;
    const dailyPaceCur = wm.units / wDays;
    const paceVs30 = (wk !== "30d" && dailyPace30 > 0) ? Math.round(((dailyPaceCur - dailyPace30) / dailyPace30) * 100) : null;
    const gParts = (s.gate_summary || "").split("｜");
    const gClass = (ic) => ic === "🔴" ? "g-red" : (ic === "🟡" ? "g-amber" : (ic === "🟢" ? "g-green" : ""));

    const cmpRows = [["7d", "近 7 天", 7, w7], ["14d", "近 14 天", 14, w14], ["30d", "近 30 天", 30, w30]].map(([k, lbl, days, obj]) => {
      const prCls = obj.profit_rate >= 10 ? "text-green" : (obj.profit_rate < 0 ? "text-red" : "text-amber");
      const daySales = obj.sales / days;
      const dayUnits = obj.units / days;
      return `
        <tr class="clickable ${wk === k ? "cmp-row-active" : ""}" onclick="window.setWindowPeriod('${k}')">
          <td><strong>${lbl}</strong> ${wk === k ? `<span class="badge b-indigo">当前</span>` : ""}<div class="text-muted num" style="font-size:10.5px;">${esc(getWinRangeText(k))}</div></td>
          <td class="text-right num"><strong>${fmtMoney(obj.sales, sym)}</strong><div class="text-muted" style="font-size:10.5px;">日均 ${fmtMoney(daySales, sym)}</div></td>
          <td class="text-right num"><strong>${fmtInt(obj.units)}件</strong><div class="text-muted" style="font-size:10.5px;">日均 ${dayUnits.toFixed(1)}件</div></td>
          <td class="text-right num ${prCls}"><strong>${fmtMoney(obj.profit, sym)}</strong></td>
          <td class="text-right num ${prCls}"><strong>${obj.profit_rate}%</strong></td>
          <td class="text-right num">${fmtMoney(obj.ad_cost, sym)}</td>
          <td class="text-right num">${obj.tacos}%</td>
          <td class="text-right num">${sym}${obj.cpa}</td>
          <td class="text-right num">${obj.cvr}%</td>
          <td class="text-right num">${obj.nat_share}%</td>
        </tr>`;
    }).join("");

    const heroHtml = `
      <div class="hero-box">
        ${fmtThumb(s.image_url, 78, "hero-img", "hero-img-ph")}
        <div class="hero-info">
          <div class="hero-title-row">
            <span class="badge b-dark">${esc(s.shop_label)}</span>
            <span class="hero-name">${esc(s.short_name)}</span>
            <span class="badge b-indigo">${esc(s.owner)}</span>
            <span class="badge ${s.is_clearance ? "b-red" : "b-slate"}">${esc(s.mission_stage)}</span>
            ${(s.active_coupons || []).map((cp) => `<span class="badge b-amber">🏷️ 在跑券 ${esc(cp)}</span>`).join("")}
            ${s.efn_mirrored_qty > 0 ? `<span class="badge b-red">🇪🇺 已剔UK-EFN假镜像 ${s.efn_mirrored_qty}件</span>` : ""}
          </div>
          <div class="hero-live-title">${esc(s.live_title)}</div>
          <div class="hero-links">
            <button class="btn-sm num" onclick="window.copyText('${esc(s.parent_asin)}')">父ASIN: ${esc(s.parent_asin)} 📋</button>
            <button class="btn-sm num" onclick="window.copyText('${esc(s.hero_asin)}')">主推子体: ${esc(s.hero_asin)} 📋</button>
            <a class="btn-sm" href="${esc(d.amz_url)}" target="_blank">↗ 亚马逊前台</a>
            <a class="btn-sm" href="${esc(furls.profile_table)}" target="_blank">✏️ 飞书单品档案</a>
            <button class="btn-sm" onclick="window.copyText(window.location.href)">🔗 复制直达链接</button>
          </div>
        </div>
        <div class="gates-bar">
          <div class="gate-pill ${gClass(s.gates.profit)}">${esc(gParts[0] || ("利润" + s.gates.profit))}</div>
          <div class="gate-pill ${gClass(s.gates.inventory)}">${esc(gParts[1] || ("库存" + s.gates.inventory))}</div>
          <div class="gate-pill ${gClass(s.gates.reputation)}">${esc(gParts[2] || ("口碑" + s.gates.reputation))}</div>
        </div>
      </div>

      ${renderWindowSwitcher("📅 单品经营周期切换（点击即时对照 7/14/30 天实盘）：")}

      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">近 ${wk} 销售额 / 销量</div>
          <div class="kpi-value num">${fmtMoney(wm.sales, sym)}</div>
          <div class="kpi-sub num">${fmtInt(wm.units)} 件 (日均 ${(wm.units / wDays).toFixed(1)})${uDelta !== null ? ` · <span class="${uDelta >= 0 ? "text-green" : "text-red"}">${uDelta >= 0 ? "+" : ""}${uDelta}%</span> vs上周` : (paceVs30 !== null ? ` · <span class="${paceVs30 >= 0 ? "text-green" : "text-red"}">${paceVs30 >= 0 ? "+" : ""}${paceVs30}%</span> vs30d日均` : "")}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">近 ${wk} 净利润 / 净利率</div>
          <div class="kpi-value num ${mCls}">${fmtMoney(wm.profit, sym)}</div>
          <div class="kpi-sub num">净利率 <strong class="${mCls}">${wm.profit_rate}%</strong>（健康线 ≥10%）</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">近 ${wk} 广告 / CPA vs 毛利</div>
          <div class="kpi-value num">${fmtMoney(wm.ad_cost, sym)}</div>
          <div class="kpi-sub num">TACOS ${wm.tacos}% · CPA ${sym}${wm.cpa} / 毛利 ${sym}${s.pre_ad_gp}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">近 ${wk} 转化率 CVR / 自然占比</div>
          <div class="kpi-value num">${wm.cvr}%</div>
          <div class="kpi-sub num">自然订单占比 <strong>${wm.nat_share}%</strong></div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">物理可售 / 含转运 / 在途</div>
          <div class="kpi-value num ${s.dos < 15 && s.units_7d >= 3 ? "text-red" : ""}">${s.avail} <span style="font-size:13px;">(${s.dos >= 300 ? "300d+" : s.dos + "d"})</span></div>
          <div class="kpi-sub num">转运 ${s.fc_transfer} (${s.dos_onhand >= 300 ? "300d+" : s.dos_onhand + "d"}) · 在途 ${s.in_transit}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">评分星级 / 30d 退货率</div>
          <div class="kpi-value num ${s.rating_curr > 0 && s.rating_curr < 4.2 ? "text-red" : ""}">${s.rating_curr > 0 ? s.rating_curr + "★" : "暂无"}</div>
          <div class="kpi-sub num">${s.rcnt_curr} 评 · 30d退 <strong>${s.ret_rate_30d}%</strong> (${s.ret_30d}件)</div>
        </div>
      </div>

      <div class="cmp-strip">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:7px;">
          <span style="font-size:12.5px;font-weight:700;color:#0f172a;">📊 7天 / 14天 / 30天 经营指标横向对照（点击任意行切换上方 KPI 周期）</span>
          <span class="text-muted num" style="font-size:11.5px;">7d vs 30d 净利率差：<strong class="${(w7.profit_rate - w30.profit_rate) >= 0 ? "text-green" : "text-red"}">${(w7.profit_rate - w30.profit_rate) >= 0 ? "+" : ""}${(w7.profit_rate - w30.profit_rate).toFixed(1)}pp</strong> · TACOS差：<strong>${(w7.tacos - w30.tacos) >= 0 ? "+" : ""}${(w7.tacos - w30.tacos).toFixed(1)}pp</strong></span>
        </div>
        <div class="tbl-wrap tbl-compact">
          <table>
            <thead><tr>
              <th>统计周期</th><th class="text-right">销售额(日均)</th><th class="text-right">销量(日均)</th>
              <th class="text-right">净利润</th><th class="text-right">净利率</th><th class="text-right">广告花费</th>
              <th class="text-right">TACOS</th><th class="text-right">广告CPA</th><th class="text-right">转化CVR</th><th class="text-right">自然占比</th>
            </tr></thead>
            <tbody>${cmpRows}</tbody>
          </table>
        </div>
      </div>

      <div class="grid-2-eq" style="margin-bottom:16px;">
        <div class="card" style="margin-bottom:0;">${buildSvgLineChart(d.history_series, "profit_rate_7d", "近 10 期 · 整体净利率(%) 趋势", "#4f46e5", { unit: "%", refLine: 10, refColor: "#059669", refLabel: "健康线 10%" })}</div>
        <div class="card" style="margin-bottom:0;">${buildSvgLineChart(d.history_series, "sales_7d", `近 10 期 · 7d 销售额(${sym}) 趋势`, "#0ea5e9", { prefix: sym, minZero: true, isMoney: true })}</div>
      </div>

      <div class="subtabs">
        <button class="subtab ${state.activeTab === "cards" ? "active" : ""}" data-tab="cards">📋 行动卡 (${d.cards.length}·${d.timeline.length}历)</button>
        <button class="subtab ${state.activeTab === "inventory" ? "active" : ""}" data-tab="inventory">📦 FBA库存 (${d.children.length})</button>
        <button class="subtab ${state.activeTab === "supply" ? "active" : ""}" data-tab="supply">🏭 中台父子件${(d.supply_chain && d.supply_chain.summary && (d.supply_chain.summary.can_assemble_skus + d.supply_chain.summary.need_chase_skus) > 0) ? ` <span class="badge b-amber">${d.supply_chain.summary.can_assemble_skus + d.supply_chain.summary.need_chase_skus}</span>` : ""}</button>
        <button class="subtab ${state.activeTab === "ads" ? "active" : ""}" data-tab="ads">🎯 广告4版位 (${d.ads.campaigns.length})</button>
        <button class="subtab ${state.activeTab === "market" ? "active" : ""}" data-tab="market">🏆 竞品·词·档案 (${d.market.keywords.length})</button>
        <button class="subtab ${state.activeTab === "kwlib" ? "active" : ""}" data-tab="kwlib">📚 词库 &amp; 词根</button>
      </div>
      <div id="tabBody"></div>
    `;

    $("viewRoot").innerHTML = heroHtml;
    $("viewRoot").querySelectorAll(".subtab").forEach((btn) => {
      btn.onclick = () => {
        state.activeTab = btn.dataset.tab;
        renderListingDetail();
      };
    });
    renderActiveTab(d);
  }

  function renderActiveTab(d) {
    const root = $("tabBody");
    const s = d.summary;
    const sym = s.sym;

    if (state.activeTab === "kwlib") {
      if (window.KwLib) {
        window.KwLib.mountForListing(s.shop_label, s.parent_asin, "tabBody");
      } else {
        root.innerHTML = `<div class="empty-state">词库引擎模块加载中...</div>`;
      }
      return;
    }

    if (state.activeTab === "cards") {
      const defOp = s.owner && ["林倩芬", "孙子琴", "黄柳怡", "肖雨(21EU)"].includes(s.owner) ? s.owner : "林倩芬";
      const cardsHtml = d.cards.map((c, idx) => {
        const pCls = c.priority === "🔴 P0" ? "p0" : (c.priority === "🟡 P1" ? "p1" : "p2");
        const bCls = c.priority === "🔴 P0" ? "b-red" : (c.priority === "🟡 P1" ? "b-amber" : "b-green");
        const wfb = c.wb_feedback;
        const formOpen = state.openFeedbackCardIdx === idx;
        let fbBlock = "";
        if (wfb && !formOpen) {
          const isRej = wfb.status === "❌ 驳回";
          fbBlock = `
            <div class="fb-done ${isRej ? "rej" : ""}">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;">
                <div>
                  <strong>${esc(wfb.status)}</strong> · ${esc(wfb.operator)} · <span class="num">${esc((wfb.timestamp || "").slice(5, 16))}</span>
                  ${(wfb.action_tags || []).map((t) => `<span class="badge b-indigo">${esc(t)}</span>`).join(" ")}
                  <span class="badge ${wfb.feishu_synced ? "b-green" : "b-amber"}">${wfb.feishu_synced ? "已同步飞书" : "本地已存"}</span>
                  ${wfb.silence_until ? `<span class="text-muted">静默至 ${esc(wfb.silence_until)}</span>` : ""}
                </div>
                <button class="btn-sm" onclick="window.toggleCardFbForm(${idx})">✏️ 修改/追加</button>
              </div>
              <div style="margin-top:4px;color:#0f172a;">
                ${wfb.before_after ? `<strong>调前→调后：</strong>${esc(wfb.before_after)} ｜ ` : ""}${esc(wfb.feedback)}
              </div>
            </div>`;
        } else if (formOpen) {
          const prevTags = new Set((wfb && wfb.action_tags) || []);
          fbBlock = `
            <div class="fb-box" data-card-idx="${idx}">
              <div class="fb-row">
                <select class="fb-select" id="fbStatus_${idx}">
                  <option value="✅ 已执行" ${(!wfb || wfb.status === "✅ 已执行") ? "selected" : ""}>✅ 已执行</option>
                  <option value="🔧 微调执行" ${(wfb && wfb.status === "🔧 微调执行") ? "selected" : ""}>🔧 微调执行</option>
                  <option value="❌ 驳回" ${(wfb && wfb.status === "❌ 驳回") ? "selected" : ""}>❌ 驳回</option>
                </select>
                <select class="fb-select" id="fbOp_${idx}">
                  <option value="林倩芬" ${((wfb ? wfb.operator : defOp) === "林倩芬") ? "selected" : ""}>林倩芬</option>
                  <option value="孙子琴" ${((wfb ? wfb.operator : defOp) === "孙子琴") ? "selected" : ""}>孙子琴</option>
                  <option value="黄柳怡" ${((wfb ? wfb.operator : defOp) === "黄柳怡") ? "selected" : ""}>黄柳怡</option>
                  <option value="肖雨(21EU)" ${((wfb ? wfb.operator : defOp) === "肖雨(21EU)") ? "selected" : ""}>肖雨(21EU)</option>
                  <option value="宋萧帆" ${((wfb ? wfb.operator : defOp) === "宋萧帆") ? "selected" : ""}>宋萧帆</option>
                </select>
                <input class="fb-input" id="fbBA_${idx}" style="flex:1;min-width:200px;" placeholder="调前→调后参数（如 Coupon 20%→10% / Bid $1.1→$0.8 / 否词3个）" value="${esc((wfb && wfb.before_after) || "")}" />
              </div>
              <div class="fb-row" id="fbTags_${idx}">
                <span class="text-muted" style="font-size:11px;">动作标签：</span>
                ${ACTION_TAG_PRESETS.map((t) => `<span class="tag-chip ${prevTags.has(t) ? "on" : ""}" onclick="this.classList.toggle('on')">${esc(t)}</span>`).join("")}
              </div>
              <div class="fb-row" style="margin-bottom:0;">
                <input class="fb-input" id="fbTxt_${idx}" style="flex:1;" placeholder="详细执行说明或驳回理由（≥4字，将同步留痕飞书并自动入T+3/T+7回测）" value="${esc((wfb && wfb.feedback) || "")}" />
                <button class="btn-sm btn-primary" id="fbSubmit_${idx}" onclick="window.submitCardFb(${idx})">💾 提交并同步飞书</button>
                <button class="btn-sm" onclick="window.toggleCardFbForm(null)">取消</button>
              </div>
            </div>`;
        } else {
          fbBlock = `
            <div style="margin-top:8px;display:flex;justify-content:flex-end;gap:6px;">
              <button class="btn-sm btn-primary" onclick="window.toggleCardFbForm(${idx})">✏️ 填写执行动作 &amp; 反馈（同步飞书）</button>
            </div>`;
        }
        return `
          <div class="acard ${pCls}">
            <div class="acard-head">
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                <span class="badge ${bCls}">${esc(c.priority)}</span>
                <span class="badge b-indigo">${esc(c.card_type)}</span>
                <span class="badge ${c.queue === "主推送队列" ? "b-red" : "b-slate"}">${c.queue === "主推送队列" ? "🔥 今日主推" : "📦 待办池"}</span>
                ${wfb ? `<span class="badge b-green">${esc(wfb.status)}</span>` : ""}
              </div>
              <span class="text-muted num" style="font-size:11.5px;">预估周影响 ${fmtMoney(c.est_impact_usd)}</span>
            </div>
            <div class="acard-body">
              <div class="acard-sec">
                <div class="acard-sec-lbl">🎯 精确对象</div>
                <div class="acard-obj">${formatRichInline(c.target_object)}</div>
              </div>
              <div class="acard-sec">
                <div class="acard-sec-lbl">📌 触发证据（点击蓝色词签可直接复制）</div>
                ${formatEvidenceHtml(c.trigger_evidence)}
              </div>
              <div class="acard-sec">
                ${formatActionHtml(c.single_action)}
              </div>
              <div class="acard-sec">
                <div class="kpi-bar"><strong>🎯 验证目标：</strong>${formatRichInline(c.verify_kpi)}</div>
              </div>
              ${fbBlock}
            </div>
          </div>`;
      }).join("") || `<div class="empty-state">当前无待处理行动卡（可能已健康达标、已清仓静默，或在分级静默保护期内）</div>`;

      const silHtml = d.silenced.length ? `
        <div class="card" style="background:#f8fafc;">
          <div class="card-title"><span>🔇 当前处于分级静默免打扰期的同类动作（${d.silenced.length} 条）</span></div>
          ${d.silenced.map((x) => `
            <div style="font-size:12px;padding:4px 0;border-bottom:1px dashed #e2e8f0;">
              <span class="badge b-slate">${esc(x.card_type)}</span>
              状态 <strong>${esc(x.status)}</strong> · 反馈日 ${esc(x.feedback_date)} → 静默至 <strong>${esc(x.silence_until)}</strong>
            </div>`).join("")}
        </div>` : "";

      const proFormHtml = state.showProactiveForm ? `
        <div class="fb-box" style="margin-bottom:12px;border-color:#a5b4fc;background:#f8faff;">
          <div style="font-weight:700;font-size:12.5px;margin-bottom:7px;color:#312e81;">➕ 记录本品主动调整（非卡片触发的日常调价/改券/调Bid/组装催货，自动拍T+0快照入T+3/T+7回测）</div>
          <div class="fb-row">
            <select class="fb-select" id="adjOp">
              <option value="林倩芬" ${defOp === "林倩芬" ? "selected" : ""}>林倩芬</option>
              <option value="孙子琴" ${defOp === "孙子琴" ? "selected" : ""}>孙子琴</option>
              <option value="黄柳怡" ${defOp === "黄柳怡" ? "selected" : ""}>黄柳怡</option>
              <option value="肖雨(21EU)" ${defOp === "肖雨(21EU)" ? "selected" : ""}>肖雨(21EU)</option>
              <option value="宋萧帆">宋萧帆</option>
            </select>
            <select class="fb-select" id="adjType">
              <option value="广告调优" ${(!state._prefillAdjType || state._prefillAdjType === "广告调优") ? "selected" : ""}>广告调优</option>
              <option value="收券/价格调整" ${state._prefillAdjType === "收券/价格调整" ? "selected" : ""}>收券/价格调整</option>
              <option value="提交组装/催采购" ${state._prefillAdjType === "提交组装/催采购" ? "selected" : ""}>提交组装/催采购</option>
              <option value="否词/加机会词" ${state._prefillAdjType === "否词/加机会词" ? "selected" : ""}>否词/加机会词</option>
              <option value="主图/文案/评论维护" ${state._prefillAdjType === "主图/文案/评论维护" ? "selected" : ""}>主图/文案/评论维护</option>
            </select>
            <input class="fb-input" id="adjObj" style="flex:1;" placeholder="作用对象（如活动名/子体ASIN/子件SKU）" value="${esc(state._prefillAdjObj || "")}" />
          </div>
          <div class="fb-row">
            <input class="fb-input" id="adjBA" style="flex:1;" placeholder="调前→调后动作（如 Coupon 20%→10% / 催朱琚加急1849717）" value="${esc(state._prefillAdjBA || "")}" />
          </div>
          <div class="fb-row" style="margin-bottom:0;">
            <input class="fb-input" id="adjNote" style="flex:1;" placeholder="调整原因与预期效果（≥4字）" />
            <button class="btn-sm btn-primary" id="btnSaveAdj" onclick="window.submitProactiveAdj()">💾 留痕并同步飞书</button>
            <button class="btn-sm" onclick="window.toggleProactiveForm(false)">收起</button>
          </div>
        </div>` : "";

      const tlHtml = d.timeline.map((h) => {
        const g = String(h.verified_grade || "");
        const dotCls = g.includes("显著有效") ? "win" : (g.includes("恶化") ? "worse" : (g.includes("驳回") ? "rej" : (g.includes("改善") ? "imp" : "")));
        const bCls = dotCls === "win" ? "b-green" : (dotCls === "worse" ? "b-red" : (dotCls === "imp" ? "b-amber" : "b-slate"));
        return `
          <div class="tl-item">
            <div class="tl-dot ${dotCls}"></div>
            <div class="tl-box">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:4px;">
                <div>
                  <strong class="num">${esc(h.feedback_date || h.push_date)}</strong>
                  <span class="badge b-indigo">${esc(h.card_type)}</span>
                  <span class="badge b-slate">${esc(h.status)}</span>
                  ${h.source === "workbench" ? `<span class="badge b-green">🖥️ 中台留痕</span>` : ""}
                </div>
                <span class="badge ${bCls}">${esc(h.playbook_tier || h.verified_grade || "待验真")}</span>
              </div>
              <div style="font-size:12px;color:#0f172a;line-height:1.55;"><strong>运营动作：</strong>${formatRichInline(h.feedback || "（未填具体备注）")}</div>
              ${h.verified_delta_text ? `<div class="delta-box"><strong>📊 T+3/T+7 实测回测：</strong><div style="margin-top:3px;">${formatDeltaHtml(h.verified_delta_text)}</div></div>` : ""}
              ${h.verified_sop ? `<div style="font-size:11.5px;color:#059669;margin-top:5px;line-height:1.5;"><strong>🏆 沉淀 SOP：</strong>${formatRichInline(h.verified_sop)}</div>` : ""}
            </div>
          </div>`;
      }).join("") || `<div class="empty-state">该 Listing 尚无历史调优与回测记录</div>`;

      root.innerHTML = `
        <div class="grid-2">
          <div>
            <div class="card">
              <div class="card-title">
                <span>🎯 当前该 Listing 全量行动卡（${d.cards.length} 张 · 可直接中台填反馈）</span>
                <span class="badge b-green">提交即同步飞书</span>
              </div>
              ${cardsHtml}
            </div>
            ${silHtml}
          </div>
          <div class="card">
            <div class="card-title">
              <span>🕒 历史调优留痕 &amp; T+3/T+7 回测轴（${d.timeline.length} 条）</span>
              <button class="btn-sm btn-primary" onclick="window.toggleProactiveForm(true)">➕ 记录主动调整</button>
            </div>
            ${proFormHtml}
            <div class="timeline">${tlHtml}</div>
          </div>
        </div>`;
      return;
    }

    if (state.activeTab === "inventory") {
      const chs = d.children;
      const totAv = chs.reduce((a, c) => a + c.available, 0);
      const totTr = chs.reduce((a, c) => a + c.fc_transfer, 0);
      const totInb = chs.reduce((a, c) => a + c.inbound_total, 0);
      const tot180 = chs.reduce((a, c) => a + c.age_180_plus, 0);
      const totUnf = chs.reduce((a, c) => a + c.unfulfillable, 0);
      const sumAll = Math.max(1, totAv + totTr + totInb + totUnf);

      const rows = chs.map((c) => {
        const trCls = c.is_efn_mirror ? "tr-efn" : (c.is_hero ? "tr-hero" : "");
        const bbHtml = c.buybox === true ? `<span class="badge b-green">✅ 拥有</span>` : (c.buybox === false ? `<span class="badge b-red">🚨 丢失</span>` : `<span class="text-muted">—</span>`);
        const avHtml = c.is_efn_mirror
          ? `<span class="text-red">0</span> <span class="badge b-red" title="欧盟本地0库存，后台显示为英国仓EFN镜像">UK镜像${c.available_raw}</span>`
          : `<strong class="${c.available === 0 ? "text-red" : ""}">${c.available}</strong>`;
        return `
          <tr class="${trCls}">
            <td class="num">
              <strong>${esc(c.asin)}</strong> ${c.is_hero ? `<span class="badge b-indigo">⭐主推</span>` : ""}
              <div class="text-muted" style="font-size:11px;">${esc(c.sku)}</div>
            </td>
            <td>${esc(c.variation)}<div class="text-muted" style="font-size:11px;">中台SKU: ${esc(c.commodity_sku || "—")}</div></td>
            <td class="text-right num">${c.price > 0 ? sym + c.price.toFixed(2) : "—"}</td>
            <td>${bbHtml}<div class="text-muted" style="font-size:11px;">${esc(c.status)}</div></td>
            <td class="text-right num">${c.fba_fee > 0 ? sym + c.fba_fee.toFixed(2) : "—"}</td>
            <td class="text-right num">${avHtml}</td>
            <td class="text-right num">${c.fc_transfer}</td>
            <td class="text-right num">${c.inbound_total}${c.inbound_total > 0 ? `<div class="text-muted" style="font-size:10.5px;">备${c.inbound_working}/发${c.inbound_shipped}/收${c.inbound_receiving}</div>` : ""}</td>
            <td class="text-right num ${c.age_180_plus > 0 ? "text-amber" : "text-muted"}">${c.age_180_plus}</td>
          </tr>`;
      }).join("");

      root.innerHTML = `
        <div class="card">
          <div class="card-title">
            <span>📊 亚马逊 FBA 5 级物理库存结构瀑布</span>
            <button class="btn-sm btn-primary" onclick="window.switchDetailTab('supply')">🏭 切换独立「易数中台父子件库存 &amp; 催货」看板 →</button>
          </div>
          <div class="stack-bar">
            <div class="stack-seg" style="width:${(totAv / sumAll * 100).toFixed(1)}%;background:#059669;" title="物理可售 ${totAv}"></div>
            <div class="stack-seg" style="width:${(totTr / sumAll * 100).toFixed(1)}%;background:#3b82f6;" title="库间转运 ${totTr}"></div>
            <div class="stack-seg" style="width:${(totInb / sumAll * 100).toFixed(1)}%;background:#8b5cf6;" title="FBA在途 ${totInb}"></div>
            <div class="stack-seg" style="width:${(totUnf / sumAll * 100).toFixed(1)}%;background:#94a3b8;" title="不可售 ${totUnf}"></div>
          </div>
          <div class="legend-row num">
            <span><i class="leg-dot" style="background:#059669;"></i>物理可售 <strong>${fmtInt(totAv)}</strong></span>
            <span><i class="leg-dot" style="background:#3b82f6;"></i>库间转运/处理 <strong>${fmtInt(totTr)}</strong></span>
            <span><i class="leg-dot" style="background:#8b5cf6;"></i>FBA在途 <strong>${fmtInt(totInb)}</strong></span>
            <span><i class="leg-dot" style="background:#d97706;"></i>库龄&gt;180d <strong>${fmtInt(tot180)}</strong></span>
            <span><i class="leg-dot" style="background:#94a3b8;"></i>不可售 <strong>${fmtInt(totUnf)}</strong></span>
          </div>
        </div>
        <div class="card">
          <div class="card-title"><span>📦 全子体亚马逊 FBA 库存 &amp; 配送费体检表（共 ${chs.length} 个子体）</span></div>
          <div class="tbl-wrap tbl-compact">
            <table>
              <thead><tr>
                <th>子 ASIN / SKU</th><th>规格 / 中台SKU</th><th class="text-right">标价</th><th>BuyBox</th>
                <th class="text-right">FBA费</th><th class="text-right">物理可售</th><th class="text-right">转运</th>
                <th class="text-right">FBA在途</th><th class="text-right">&gt;180d</th>
              </tr></thead>
              <tbody>${rows || `<tr><td colspan="9"><div class="empty-state">暂无子体明细</div></td></tr>`}</tbody>
            </table>
          </div>
        </div>`;
      return;
    }

    if (state.activeTab === "supply") {
      const sc = d.supply_chain || { connected: false, items: [], summary: {} };
      if (!sc.connected) {
        root.innerHTML = `<div class="empty-state">易数中台库存快照尚未拉取，请运行 pull_lingxi_yishu_inventory.py 并点击顶栏「🔄 刷新」。</div>`;
        return;
      }
      const sm = sc.summary || {};
      const fltMode = state.supplyFilter || "all";
      const itemsAll = sc.items || [];
      const itemsShow = itemsAll.filter((it) => {
        if (fltMode === "action") return ["indigo", "amber", "red"].includes(it.decision_level);
        if (fltMode === "bom") return it.is_bom;
        return true;
      });

      const cardsHtml = itemsShow.map((it) => {
        const bCls = it.decision_level === "red" ? "b-red" : (it.decision_level === "amber" ? "b-amber" : (it.decision_level === "indigo" ? "b-indigo" : (it.decision_level === "green" ? "b-green" : "b-slate")));
        const sibEntries = Object.entries(it.sibling_whs || {});
        const sibTxt = sibEntries.length
          ? sibEntries.map(([w, v]) => `${w}:${v.total}件(可用${v.avail})`).join(" · ")
          : "";
        const outTxt = (it.outsourcing_orders || []).map((o) => `${o.order_no}(${o.status}·${o.qty}套)`).join(" / ");
        const poTxt = (it.open_pos || []).map((p) => `${p.po_no}[${p.buyer || "?"}·${p.supplier_code || ""}·${p.status}·${p.create_time}]`).join(" / ");

        const copyMsg = `[${s.shop_label} ${s.parent_asin}/${it.asin}｜中台SKU:${it.commodity_sku}｜仓:${it.warehouse}] ${it.decision_tag}：${it.decision_text}`;

        let bomHtml = "";
        if (it.is_bom && it.bom_children && it.bom_children.length) {
          const bRows = it.bom_children.map((c) => {
            const p0 = (c.open_pos || [])[0];
            const poCell = p0
              ? `<span class="num">${esc(p0.po_no)}</span> <span class="badge b-slate">${esc(p0.status)}</span><div class="text-muted num" style="font-size:10.5px;">${esc(p0.create_time)} · 供:${esc(c.supplier_code || p0.supplier_code || "—")}</div>`
              : `<span class="text-muted">无在途PO${c.supplier_code ? " · 供:" + esc(c.supplier_code) : ""}</span>`;
            return `
              <tr class="${c.is_bottleneck ? "tr-bn" : ""}">
                <td class="num">
                  <strong>${esc(c.child_sku)}</strong>
                  ${c.is_bottleneck ? `<span class="badge b-red">🔴瓶颈</span>` : ""}
                </td>
                <td style="max-width:210px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${esc(c.name)}">${esc(c.name || "—")}</td>
                <td class="text-right num">×${c.ratio}${c.loss_rate > 0 ? `<span class="text-muted">(+${c.loss_rate}%)</span>` : ""}</td>
                <td class="text-right num">
                  <strong class="${c.available_qty === 0 ? "text-red" : "text-green"}">${fmtInt(c.total_qty)}</strong>
                  <div class="text-muted" style="font-size:10.5px;">可${fmtInt(c.available_qty)}/锁${fmtInt(c.locked_qty)}</div>
                </td>
                <td class="text-right num ${c.sets_possible === 0 ? "text-red" : "text-green"}"><strong>${fmtInt(c.sets_possible)}套</strong></td>
                <td class="text-right num ${c.purchasing_qty > 0 ? "text-amber" : "text-muted"}">${fmtInt(c.purchasing_qty)}${c.pending_shelf_qty > 0 ? `<div class="text-amber" style="font-size:10.5px;">待上架${c.pending_shelf_qty}</div>` : ""}</td>
                <td>${c.buyer ? `<span class="badge b-indigo">${esc(c.buyer)}</span>` : `<span class="text-muted">—</span>`}</td>
                <td>${poCell}</td>
              </tr>`;
          }).join("");
          bomHtml = `
            <div style="margin-top:9px;">
              <div style="font-size:11.5px;font-weight:700;color:#334155;margin-bottom:5px;display:flex;justify-content:space-between;align-items:center;">
                <span>🔩 BOM 子件清单（共 ${it.bom_children.length} 个子件 · 按仓内可用木桶可组装 <strong class="${it.assemblable_sets > 0 ? "text-green" : "text-red"}">${fmtInt(it.assemblable_sets)} 套</strong>）</span>
              </div>
              <div class="tbl-wrap tbl-compact">
                <table>
                  <thead><tr>
                    <th>子件SKU</th><th>子件品名</th><th class="text-right">配比</th><th class="text-right">仓内已到货</th>
                    <th class="text-right">可组套数</th><th class="text-right">在采未到货</th><th>对应采购员</th><th>最新待到货PO / 供应商</th>
                  </tr></thead>
                  <tbody>${bRows}</tbody>
                </table>
              </div>
            </div>`;
        }

        return `
          <div class="sc-sku-card lvl-${esc(it.decision_level)}">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;flex-wrap:wrap;">
              <div>
                <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                  <strong class="num">${esc(it.asin)}</strong>
                  ${it.is_hero ? `<span class="badge b-indigo">⭐主推子体</span>` : ""}
                  <span class="badge b-slate">${esc(it.variation)}</span>
                  <span class="badge b-dark num">中台父件SKU: ${esc(it.commodity_sku || "未关联")}</span>
                  ${it.is_bom ? `<span class="badge b-indigo">🔩 BOM组装件(${it.bom_children.length}子件)</span>` : `<span class="badge b-slate">单品直采</span>`}
                </div>
                <div class="num text-muted" style="font-size:11.5px;margin-top:4px;">
                  FBA可售 <strong style="color:#0f172a;">${fmtInt(it.fba_avail)}</strong> / FBA在途 ${fmtInt(it.fba_inbound)}
                  ｜ <strong>${esc(it.warehouse)} 成品已到货 ${fmtInt(it.parent_total)}</strong>（可用 ${fmtInt(it.parent_avail)} / 锁定备货 ${fmtInt(it.parent_locked)}）
                  ｜ 成品在采 <strong class="${it.parent_purchasing > 0 ? "text-amber" : ""}">${fmtInt(it.parent_purchasing)}</strong>
                  ${it.parent_pending_shelf > 0 ? ` ｜ <span class="text-amber">待质检上架 ${it.parent_pending_shelf}</span>` : ""}
                  ${it.buyer ? ` ｜ 成品采购: <strong>${esc(it.buyer)}</strong>` : ""}
                </div>
                ${outTxt ? `<div style="font-size:11.5px;color:#4338ca;margin-top:3px;"><strong>🔧 在跑组装单：</strong>${esc(outTxt)}</div>` : ""}
                ${poTxt ? `<div style="font-size:11.5px;color:#b45309;margin-top:3px;"><strong>📄 成品在途PO：</strong>${esc(poTxt)}</div>` : ""}
                ${sibTxt ? `<div style="font-size:11.5px;color:#059669;margin-top:3px;"><strong>🔄 灵犀兄弟仓余量（可调拨参考）：</strong>${esc(sibTxt)}</div>` : ""}
              </div>
              <div style="display:flex;flex-direction:column;align-items:flex-end;gap:5px;">
                <span class="badge ${bCls}" style="font-size:12px;padding:4px 9px;">${esc(it.decision_tag)}</span>
                <div style="display:flex;gap:5px;">
                  <button class="btn-sm" onclick="window.copyText(${JSON.stringify(copyMsg).replace(/"/g, "&quot;")})">📋 复制催货/组装话术</button>
                  <button class="btn-sm" onclick="window.logSupplyAction(${JSON.stringify(it.commodity_sku || it.asin).replace(/"/g, "&quot;")}, ${JSON.stringify(it.decision_tag).replace(/"/g, "&quot;")})">📝 记入留痕</button>
                </div>
              </div>
            </div>
            <div style="margin-top:7px;padding:6px 10px;border-radius:7px;background:#f8fafc;border:1px solid #e2e8f0;font-size:12px;color:#0f172a;">
              <strong>💡 联动建议：</strong>${esc(it.decision_text)}
            </div>
            ${bomHtml}
          </div>`;
      }).join("") || `<div class="empty-state">当前筛选条件下无匹配子体</div>`;

      root.innerHTML = `
        <div class="kpi-grid" style="grid-template-columns:repeat(5,minmax(0,1fr));">
          <div class="kpi-card">
            <div class="kpi-label">所属易数国内专属仓</div>
            <div class="kpi-value num">${esc(sc.warehouse)}</div>
            <div class="kpi-sub num">快照小时 ${esc(sc.snapshot_hour || "—")} · 严格按店隔离</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">成品国内仓已到货</div>
            <div class="kpi-value num text-green">${fmtInt(sm.dom_arrived)}</div>
            <div class="kpi-sub num">可用 ${fmtInt(sm.dom_avail)} · 备货锁定 ${fmtInt(sm.dom_locked)}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">成品在采 / 待质检上架</div>
            <div class="kpi-value num text-amber">${fmtInt(sm.dom_purchasing)}</div>
            <div class="kpi-sub num">已签收待上架 <strong>${fmtInt(sm.pending_shelf)}</strong> 件</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">BOM 组装状态</div>
            <div class="kpi-value num" style="color:#4f46e5;">${sm.can_assemble_skus || 0} <span style="font-size:12px;font-weight:500;">款可组</span></div>
            <div class="kpi-sub num">共 ${sm.bom_skus || 0} 个BOM父件 · 在跑加工 ${sm.in_assembly_skus || 0} 款</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">催货 / 需下采 &amp; 对应采购</div>
            <div class="kpi-value num ${(sm.need_chase_skus || 0) + (sm.need_new_po_skus || 0) > 0 ? "text-red" : "text-green"}">${sm.need_chase_skus || 0}催 / ${sm.need_new_po_skus || 0}缺</div>
            <div class="kpi-sub">采购员：<strong>${esc((sm.buyers || []).join("、") || "—")}</strong></div>
          </div>
        </div>
        <div class="card">
          <div class="card-title">
            <span>🏭 易数中台父子件库存 · BOM 组装 · 采购催货联动（共 ${itemsShow.length} / ${itemsAll.length} 个子体）</span>
            <div style="display:flex;gap:5px;">
              <button class="qpill ${fltMode === "all" ? "active" : ""}" onclick="window.setSupplyFilter('all')">全部子体 (${itemsAll.length})</button>
              <button class="qpill ${fltMode === "action" ? "active" : ""}" onclick="window.setSupplyFilter('action')">仅看组装/催货/缺货</button>
              <button class="qpill ${fltMode === "bom" ? "active" : ""}" onclick="window.setSupplyFilter('bom')">仅看BOM组装件 (${sm.bom_skus || 0})</button>
            </div>
          </div>
          ${cardsHtml}
        </div>`;
      return;
    }

    if (state.activeTab === "ads") {
      const gp = s.pre_ad_gp || 0;
      const fmtPlCell = (pm) => {
        if (!pm || (pm.cost === 0 && pm.clicks === 0)) return `<span class="text-muted">—</span>`;
        const bad = gp > 0 && pm.cpa > gp * 1.1;
        const ok = gp > 0 && pm.orders > 0 && pm.cpa <= gp;
        const cls = bad ? "text-red" : (ok ? "text-green" : "");
        return `<div class="num ${cls}"><strong>${sym}${pm.cost.toFixed(1)}</strong> · ${pm.orders}单</div>
                <div class="num text-muted" style="font-size:10.5px;">CPA ${sym}${pm.cpa.toFixed(1)} · CVR ${(pm.cvr * 100).toFixed(1)}%</div>`;
      };
      const campRows = d.ads.campaigns.map((c) => {
        const t = c.total;
        const cpaCls = gp > 0 ? (t.cpa > gp * 1.1 ? "text-red" : (t.orders > 0 && t.cpa <= gp ? "text-green" : "text-amber")) : "";
        return `
          <tr>
            <td><strong>${esc(c.name)}</strong><div class="text-muted num" style="font-size:11px;">ID:${esc(c.campaign_id)} · ${esc(c.targeting_type)}${c.shared_parents > 1 ? " · 混投" : ""}</div></td>
            <td class="text-right num"><strong>${sym}${t.cost.toFixed(1)}</strong><div class="text-muted" style="font-size:11px;">${t.clicks}点/${t.orders}单</div></td>
            <td class="text-right num ${cpaCls}"><strong>${sym}${t.cpa.toFixed(2)}</strong><div class="text-muted" style="font-size:11px;">CVR ${(t.cvr * 100).toFixed(1)}%</div></td>
            <td>${fmtPlCell(c.placements.TOS)}</td>
            <td>${fmtPlCell(c.placements.ROS)}</td>
            <td>${fmtPlCell(c.placements.PP)}</td>
            <td>${fmtPlCell(c.placements["Off-Amazon"])}</td>
          </tr>`;
      }).join("");

      const negHtml = d.ads.negations.map((c) => `
        <div class="acard p0">
          <div class="acard-head"><span class="badge b-red">${esc(c.card_type)}</span><span class="text-muted" style="font-size:11.5px;">${formatRichInline(c.target_object)}</span></div>
          <div class="acard-body">
            <div class="acard-sec">${formatEvidenceHtml(c.trigger_evidence)}</div>
            <div class="acard-sec">${formatActionHtml(c.single_action)}</div>
          </div>
        </div>`).join("") || `<div class="empty-state">近 14d 无新增高耗 0 单否词/失血词根</div>`;

      const oppHtml = d.ads.opportunities.map((c) => `
        <div class="acard p2">
          <div class="acard-head"><span class="badge b-green">${esc(c.card_type)}</span><span class="badge b-slate">${esc(c.source_batch || "")}</span></div>
          <div class="acard-body">
            <div class="acard-sec">${formatEvidenceHtml(c.trigger_evidence)}</div>
            <div class="acard-sec">${formatActionHtml(c.single_action)}</div>
          </div>
        </div>`).join("") || `<div class="empty-state">当前无待加投四轨机会词（或未达净利≥10%/DoS≥15d/≥4.2★加投门禁）</div>`;

      root.innerHTML = `
        <div class="card">
          <div class="card-title">
            <span>📡 实时近 7d 广告活动 × 四版位效率矩阵（毛利红线 ${sym}${gp.toFixed(2)} · 窗口 ${esc(d.ads.placement_window)}）</span>
            <span class="badge b-indigo">绿色=CPA≤毛利 · 红色=CPA&gt;1.1×毛利</span>
          </div>
          <div class="tbl-wrap">
            <table>
              <thead><tr>
                <th>在投广告活动</th><th class="text-right">7d花费/单量</th><th class="text-right">总CPA/CVR</th>
                <th>顶部 TOS</th><th>其余位置 ROS</th><th>商品页 PP</th><th>站外 Off-Amazon</th>
              </tr></thead>
              <tbody>${campRows || `<tr><td colspan="7"><div class="empty-state">暂无近 7d 单品归属启用广告花费（或归属于多品大混投活动）</div></td></tr>`}</tbody>
            </table>
          </div>
        </div>

        <div class="grid-2-eq">
          <div class="card"><div class="card-title"><span>✂️ 精准否词 &amp; 词根否定清单（${d.ads.negations.length}）</span></div>${negHtml}</div>
          <div class="card"><div class="card-title"><span>🔎 四轨机会词加投池（${d.ads.opportunities.length}）</span></div>${oppHtml}</div>
        </div>

        <div class="card">
          <div class="card-title">
            <span>🗂️ 已建精准词库审计（防重复加投 &amp; 防误重启历史停词）</span>
            <span class="num text-muted">在投精准 ${d.ads.live_exact_total} 词 · 历史已暂停精准 ${d.ads.paused_exact_total} 词</span>
          </div>
          <div style="margin-bottom:10px;">
            <div style="font-size:12px;font-weight:600;margin-bottom:6px;color:#059669;">✅ 当前在投 SP 精准词（展示前 ${d.ads.live_exact_kws.length} 词）</div>
            <div class="chip-wrap">${d.ads.live_exact_kws.map((w) => `<span class="chip chip-green">${esc(w)}</span>`).join("") || `<span class="text-muted">无在投手动精准词记录</span>`}</div>
          </div>
          <div>
            <div style="font-size:12px;font-weight:600;margin-bottom:6px;color:#64748b;">⛔ 历史曾投但已暂停精准词（v3.7 机会词自动永久屏蔽）</div>
            <div class="chip-wrap">${d.ads.paused_exact_kws.map((w) => `<span class="chip chip-paused">${esc(w)}</span>`).join("") || `<span class="text-muted">无已暂停精准词记录</span>`}</div>
          </div>
        </div>`;
      return;
    }

    if (state.activeTab === "market") {
      const m = d.market;
      const p = m.profile;
      const med = m.comp_unit_med;
      const ratio = (med > 0 && m.our_ss.unit_price > 0) ? Math.round((m.our_ss.unit_price / med) * 100) : null;

      const compRows = m.competitors.map((c) => `
        <tr>
          <td class="num"><strong>${esc(c.asin)}</strong> ${c.is_pinned ? `<span class="badge b-indigo">📌人工锚定</span>` : ""}<div class="text-muted" style="font-size:11px;">${esc(c.brand)}</div></td>
          <td style="max-width:280px;font-size:11.5px;">${esc(c.title)}</td>
          <td class="text-right num">${sym}${c.price.toFixed(2)} / ${c.pack}件</td>
          <td class="text-right num"><strong>${sym}${c.unit_price.toFixed(2)}</strong></td>
          <td class="text-right num">${fmtInt(c.monthly_sales)}</td>
          <td class="text-right num">${c.rating}★ (${fmtInt(c.reviews)})</td>
        </tr>`).join("");

      const kwRows = m.keywords.map((k) => {
        const dTxt = k.delta == null ? "—" : (k.delta > 0 ? `<span class="text-red">↓${k.delta}</span>` : (k.delta < 0 ? `<span class="text-green">↑${Math.abs(k.delta)}</span>` : "0"));
        const exBadge = k.exact_status === "live" ? `<span class="badge b-green">在投精准</span>` : (k.exact_status === "paused" ? `<span class="badge b-slate">历史已关</span>` : `<span class="badge b-amber">未建精准</span>`);
        return `
          <tr>
            <td><strong>${esc(k.keyword)}</strong></td>
            <td class="text-right num">${fmtInt(k.vol)}</td>
            <td class="text-right num">${k.share}%</td>
            <td class="text-right num">${k.prev_rank ? "#" + k.prev_rank : "—"} → <strong>${k.curr_rank ? "#" + k.curr_rank : "—"}</strong> (${dTxt})</td>
            <td class="text-right num">${k.ad_rank ? "#" + k.ad_rank : "—"}</td>
            <td class="text-right num">${k.bid > 0 ? sym + k.bid.toFixed(2) : "—"}</td>
            <td class="text-right num">${k.purchase_rate > 0 ? k.purchase_rate + "%" : "—"}</td>
            <td>${exBadge}</td>
          </tr>`;
      }).join("");

      const rcaHtml = (m.rank_attribution || []).map((r) => `
        <div class="acard p1">
          <div class="acard-head">
            <span class="badge b-amber">🔍 自然位四维衰退归因</span>
            <strong>主词 ${formatRichInline("「" + r.primary_kw + "」")} · ${esc(r.verdict)}</strong>
          </div>
          <div class="acard-body">
            <div class="acard-sec">${formatEvidenceHtml(r.trigger_evidence)}</div>
            <div class="acard-sec">${formatActionHtml(r.single_action)}</div>
          </div>
        </div>`).join("");

      const profEditHtml = state.editingProfile ? `
        <div class="prof-form-grid">
          <div class="prof-field">
            <label>人工确认·责任运营</label>
            <select class="fb-select" id="pfOwner">
              <option value="" ${!p.confirmed_owner ? "selected" : ""}>自动识别 (${esc(s.owner)})</option>
              <option value="林倩芬" ${p.confirmed_owner === "林倩芬" ? "selected" : ""}>林倩芬</option>
              <option value="孙子琴" ${p.confirmed_owner === "孙子琴" ? "selected" : ""}>孙子琴</option>
              <option value="黄柳怡" ${p.confirmed_owner === "黄柳怡" ? "selected" : ""}>黄柳怡</option>
              <option value="肖雨(21EU)" ${p.confirmed_owner === "肖雨(21EU)" ? "selected" : ""}>肖雨(21EU)</option>
              <option value="非灵犀/不纳管" ${p.confirmed_owner === "非灵犀/不纳管" ? "selected" : ""}>非灵犀/不纳管</option>
            </select>
          </div>
          <div class="prof-field">
            <label>人工标注·产品阶段（清仓打标）</label>
            <select class="fb-select" id="pfStage">
              <option value="" ${!p.lifecycle_stage ? "selected" : ""}>自动判定 (${esc(s.mission_stage)})</option>
              <option value="正常运营" ${p.lifecycle_stage === "正常运营" ? "selected" : ""}>正常运营</option>
              <option value="新品冷启动" ${p.lifecycle_stage === "新品冷启动" ? "selected" : ""}>新品冷启动</option>
              <option value="清库存/停推" ${p.lifecycle_stage === "清库存/停推" ? "selected" : ""}>清库存/停推（永久静默补货与亏损噪音）</option>
              <option value="季节脉冲款" ${p.lifecycle_stage === "季节脉冲款" ? "selected" : ""}>季节脉冲款</option>
            </select>
          </div>
          <div class="prof-field">
            <label>人工确认·核心词（逗号分隔，3-5词）</label>
            <input class="fb-input" id="pfCoreKws" placeholder="如 piercing ball grabber, moissanite stud earrings" value="${esc((p.pinned_core_kws || []).join(", "))}" />
          </div>
          <div class="prof-field">
            <label>人工补充·排除属性/无关词（逗号分隔）</label>
            <input class="fb-input" id="pfExcl" placeholder="如 rose gold, chime, clip on" value="${esc((p.manual_excluded_attrs || []).join(", "))}" />
          </div>
          <div class="prof-field">
            <label>人工锚定·同尺寸主竞品 ASIN（逗号分隔）</label>
            <input class="fb-input" id="pfComps" placeholder="如 B0XXXXXXXX, B0YYYYYYYY" value="${esc((p.pinned_comp_asins || []).join(", "))}" />
          </div>
          <div class="prof-field">
            <label>核心词保护（30天禁否词，逗号分隔）</label>
            <input class="fb-input" id="pfProt" placeholder="防止被自动误否的战略核心词" value="${esc((p.protected_no_neg_kws || []).join(", "))}" />
          </div>
          <div style="grid-column:1/-1;display:flex;justify-content:flex-end;gap:8px;margin-top:4px;">
            <button class="btn-sm" onclick="window.toggleProfileEdit(false)">取消</button>
            <button class="btn-sm btn-primary" id="btnSaveProf" onclick="window.saveProductProfile()">💾 保存单品档案并同步飞书</button>
          </div>
        </div>` : "";

      root.innerHTML = `
        <div class="card">
          <div class="card-title">
            <span>🧬 单品规格与核心词档案（中台直编 · 实时同步飞书，绝不覆盖自动提取列）</span>
            <div style="display:flex;gap:6px;">
              <button class="btn-sm btn-primary" onclick="window.toggleProfileEdit(${!state.editingProfile})">${state.editingProfile ? "收起编辑" : "✏️ 在中台直接完善档案"}</button>
              <a class="btn-sm" href="${esc(state.overview.meta.feishu_urls.profile_table)}" target="_blank">飞书备份表 ↗</a>
            </div>
          </div>
          <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;font-size:12px;">
            <div><strong>在售色系/材质：</strong>${esc((p.active_colors || []).join("/") || "常规")} ｜ ${esc((p.materials || []).join("/") || "常规")}<div style="margin-top:4px;"><strong>主推规格：</strong>${esc(p.spec_display || "标准单款")}</div></div>
            <div><strong>自动+人工排除属性：</strong><div class="chip-wrap" style="margin-top:4px;">${[...(p.auto_excluded_attrs || []), ...(p.manual_excluded_attrs || [])].map((x) => `<span class="chip chip-red">${esc(x)}</span>`).join("") || `<span class="text-muted">无</span>`}</div></div>
            <div><strong>人工阶段标注：</strong><span class="badge b-indigo">${esc(p.lifecycle_stage || "自动判定")}</span> · <strong>确认运营：</strong>${esc(p.confirmed_owner || s.owner)}<div style="margin-top:4px;"><strong>人工置顶核心词：</strong>${esc((p.pinned_core_kws || []).join(", ") || "未指定(自动追踪)")}</div><div style="margin-top:3px;"><strong>锚定竞品：</strong>${esc((p.pinned_comp_asins || []).join(", ") || "自动匹配")}</div></div>
          </div>
          ${profEditHtml}
        </div>

        ${rcaHtml}

        <div class="card">
          <div class="card-title">
            <span>🏷️ 同规格直接竞品定价锚定（0.8×常规 / 0.6×强竞争红线）</span>
            <span class="num">${m.our_ss.unit_price > 0 ? `我方 ${sym}${m.our_ss.price}/${m.our_ss.pack}件 = <strong>${sym}${m.our_ss.unit_price}/件</strong>` : "暂无卖家精灵价格"}${med > 0 ? ` ｜ 竞品中位 <strong>${sym}${med}/件</strong>${ratio ? ` (达竞品 ${ratio}%)` : ""} · 0.8×线 ${sym}${(med * 0.8).toFixed(2)} · 0.6×线 ${sym}${(med * 0.6).toFixed(2)}` : ""}</span>
          </div>
          <div class="tbl-wrap">
            <table>
              <thead><tr><th>竞品 ASIN / 品牌</th><th>标题</th><th class="text-right">标价/件数</th><th class="text-right">单件价</th><th class="text-right">预估月销</th><th class="text-right">评分(评数)</th></tr></thead>
              <tbody>${compRows || `<tr><td colspan="6"><div class="empty-state">该 ASIN 尚未进入卖家精灵竞品缓存（周一全刷或新品增量补齐后自动呈现）</div></td></tr>`}</tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-title">
            <span>📈 核心流量词排名与精准词覆盖（近 30d 卖家精灵月均位，非今日实时前台位）</span>
            <span class="badge b-slate">缓存日期 ${esc(state.overview.meta.ss_cache_date || "—")}</span>
          </div>
          <div class="tbl-wrap">
            <table>
              <thead><tr><th>关键词</th><th class="text-right">月搜量</th><th class="text-right">流量占比</th><th class="text-right">上月→近30d月均位</th><th class="text-right">广告位</th><th class="text-right">参考CPC</th><th class="text-right">购买率</th><th>SP精准状态</th></tr></thead>
              <tbody>${kwRows || `<tr><td colspan="8"><div class="empty-state">暂无卖家精灵流量词缓存</div></td></tr>`}</tbody>
            </table>
          </div>
        </div>`;
    }
  }

  async function openListing(key) {
    state.selectedKey = key;
    const [sh, pa] = key.split("|");
    if (window.location.hash !== `#listing/${encodeURIComponent(sh)}/${encodeURIComponent(pa)}`) {
      history.replaceState(null, "", `#listing/${encodeURIComponent(sh)}/${encodeURIComponent(pa)}`);
    }
    if (state.detailCache[key]) {
      state.activeDetail = state.detailCache[key];
      renderListingDetail();
      return;
    }
    $("viewRoot").innerHTML = `<div class="empty-state">正在加载 ${esc(sh)} · ${esc(pa)} 360° 全景数据...</div>`;
    try {
      const res = await fetch(`/api/listing/${encodeURIComponent(sh)}/${encodeURIComponent(pa)}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      state.detailCache[key] = data;
      state.activeDetail = data;
      renderListingDetail();
    } catch (e) {
      $("viewRoot").innerHTML = `<div class="empty-state">加载失败：${esc(e.message)}</div>`;
    }
  }

  window.openListingKey = (k, targetTab) => {
    state.editingProfile = false;
    state.showProactiveForm = false;
    state.openFeedbackCardIdx = null;
    if (targetTab) state.activeTab = targetTab;
    openListing(k);
  };
  window.switchDetailTab = (tab) => {
    state.activeTab = tab;
    renderListingDetail();
  };
  window.setSupplyFilter = (f) => {
    state.supplyFilter = f;
    renderActiveTab(state.activeDetail);
  };
  window.logSupplyAction = (skuOrAsin, decTag) => {
    state._prefillAdjType = "提交组装/催采购";
    state._prefillAdjObj = `中台SKU ${skuOrAsin}`;
    state._prefillAdjBA = decTag;
    state.showProactiveForm = true;
    state.activeTab = "cards";
    renderListingDetail();
  };
  window.toggleCardFbForm = (idx) => {
    state.openFeedbackCardIdx = idx;
    renderActiveTab(state.activeDetail);
  };
  window.toggleProactiveForm = (on) => {
    state.showProactiveForm = !!on;
    if (!on) { state._prefillAdjType = ""; state._prefillAdjObj = ""; state._prefillAdjBA = ""; }
    renderActiveTab(state.activeDetail);
  };
  window.toggleProfileEdit = (on) => {
    state.editingProfile = !!on;
    renderActiveTab(state.activeDetail);
  };

  window.submitCardFb = async (idx) => {
    const d = state.activeDetail;
    if (!d || !d.cards[idx]) return;
    const c = d.cards[idx];
    const status = $(`fbStatus_${idx}`).value;
    const operator = $(`fbOp_${idx}`).value;
    const before_after = $(`fbBA_${idx}`).value.trim();
    const feedback = $(`fbTxt_${idx}`).value.trim();
    const tags = Array.from($(`fbTags_${idx}`).querySelectorAll(".tag-chip.on")).map((el) => el.textContent.trim());
    const btn = $(`fbSubmit_${idx}`);
    btn.disabled = true;
    btn.textContent = "⏳ 提交同步中...";
    try {
      const res = await fetch("/api/card/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          shop_label: d.summary.shop_label,
          parent_asin: d.summary.parent_asin,
          card_type: c.card_type,
          target_object: c.target_object,
          feishu_record_id: c.feishu_record_id || "",
          status, operator, action_tags: tags, before_after, feedback,
          card_obj: c,
        }),
      });
      const j = await res.json();
      if (!j.ok) {
        showToast("❌ 提交失败：" + (j.error || "未知错误"));
        btn.disabled = false;
        btn.textContent = "💾 提交并同步飞书";
        return;
      }
      if (j.listing) {
        state.detailCache[d.summary.key] = j.listing;
        state.activeDetail = j.listing;
      }
      if (j.entry && state.overview && state.overview.all_cards) {
        const fbObj = {
          status, operator, action_tags: tags, before_after, feedback,
          timestamp: j.entry.timestamp || "", silence_until: j.entry.silence_until || "",
          feishu_synced: !!j.entry.feishu_synced,
        };
        state.overview.all_cards.forEach((ac) => {
          if (ac.silence_key === j.entry.silence_key || (ac.shop_label === d.summary.shop_label && ac.parent_asin === d.summary.parent_asin && ac.card_type === c.card_type && ac.target_object === c.target_object)) {
            ac.wb_feedback = fbObj;
          }
        });
      }
      state.openFeedbackCardIdx = null;
      const syncTxt = j.entry && j.entry.feishu_synced ? "已实时同步飞书台账！" : "已本地留痕（飞书待下次同步）";
      showToast(`✅ 动作已记录，${syncTxt}`);
      renderListingDetail();
    } catch (e) {
      showToast("❌ 网络错误：" + e.message);
      btn.disabled = false;
      btn.textContent = "💾 提交并同步飞书";
    }
  };

  window.submitProactiveAdj = async () => {
    const d = state.activeDetail;
    if (!d) return;
    const operator = $("adjOp").value;
    const action_type = $("adjType").value;
    const target_object = $("adjObj").value.trim();
    const before_after = $("adjBA").value.trim();
    const feedback = $("adjNote").value.trim();
    const btn = $("btnSaveAdj");
    btn.disabled = true;
    btn.textContent = "⏳ 留痕中...";
    try {
      const res = await fetch("/api/listing/adjustment", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          shop_label: d.summary.shop_label,
          parent_asin: d.summary.parent_asin,
          operator, action_type, target_object, before_after, feedback,
        }),
      });
      const j = await res.json();
      if (!j.ok) {
        showToast("❌ 提交失败：" + (j.error || "未知错误"));
        btn.disabled = false;
        btn.textContent = "💾 留痕并同步飞书";
        return;
      }
      if (j.listing) {
        state.detailCache[d.summary.key] = j.listing;
        state.activeDetail = j.listing;
      }
      state.showProactiveForm = false;
      state._prefillAdjObj = "";
      state._prefillAdjBA = "";
      showToast(`✅ 主动调整已留痕并入T+3/T+7回测！${j.entry && j.entry.feishu_synced ? "(已同步飞书)" : ""}`);
      renderListingDetail();
    } catch (e) {
      showToast("❌ 网络错误：" + e.message);
      btn.disabled = false;
      btn.textContent = "💾 留痕并同步飞书";
    }
  };

  window.saveProductProfile = async () => {
    const d = state.activeDetail;
    if (!d) return;
    const btn = $("btnSaveProf");
    btn.disabled = true;
    btn.textContent = "⏳ 保存同步中...";
    try {
      const res = await fetch("/api/listing/profile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          shop_label: d.summary.shop_label,
          parent_asin: d.summary.parent_asin,
          operator: d.summary.owner || "中台用户",
          confirmed_owner: $("pfOwner").value,
          lifecycle_stage: $("pfStage").value,
          pinned_core_kws: $("pfCoreKws").value,
          manual_excluded_attrs: $("pfExcl").value,
          pinned_comp_asins: $("pfComps").value,
          protected_no_neg_kws: $("pfProt").value,
        }),
      });
      const j = await res.json();
      if (!j.ok) {
        showToast("❌ 保存失败：" + (j.error || "未知错误"));
        btn.disabled = false;
        btn.textContent = "💾 保存单品档案并同步飞书";
        return;
      }
      if (j.listing) {
        state.detailCache[d.summary.key] = j.listing;
        state.activeDetail = j.listing;
        const idxItem = state.overview.listings_index.find((x) => x.key === d.summary.key);
        if (idxItem) {
          idxItem.owner = j.listing.summary.owner;
          idxItem.is_clearance = j.listing.summary.is_clearance;
          idxItem.mission_stage = j.listing.summary.mission_stage;
        }
      }
      state.editingProfile = false;
      showToast(`✅ 单品档案已保存！${j.result && j.result.feishu_synced ? "已实时同步飞书档案表" : "本地已更新"}`);
      renderListingDetail();
    } catch (e) {
      showToast("❌ 网络错误：" + e.message);
      btn.disabled = false;
      btn.textContent = "💾 保存单品档案并同步飞书";
    }
  };
  window.setWindowPeriod = (wk) => {
    state.windowPeriod = wk;
    renderRail();
    if (state.mode === "overview") renderOverview();
    else if (state.mode === "catalog") renderCatalogTable();
    else if (state.mode === "listing") renderListingDetail();
  };

  window.openOwnerPending = (ow) => {
    state.filters.owner = ow || "";
    $("ownerFilter").value = ow || "";
    state.pendingFilters.scope = "push_unhandled";
    state.pendingFilters.prio = "";
    state.pendingFilters.family = "";
    history.replaceState(null, "", "#pending");
    renderQuickPills();
    renderPendingQueue();
  };

  window.openPendingFromRail = () => {
    // When clicking from left rail with a risk pill/search active, default to all_unhandled so EVERY matching card shows!
    const hasNarrowFilter = state.filters.quick !== "all" || state.filters.q.trim() || state.filters.shop;
    state.pendingFilters.scope = hasNarrowFilter ? "all_unhandled" : "push_unhandled";
    state.pendingFilters.prio = "";
    state.pendingFilters.family = "";
    history.replaceState(null, "", "#pending");
    renderPendingQueue();
  };

  window.selectPendingOwner = (ow) => {
    state.filters.owner = ow || "";
    $("ownerFilter").value = ow || "";
    renderQuickPills();
    renderPendingQueue();
  };

  window.setPendingFilter = (k, v) => {
    state.pendingFilters[k] = v;
    renderPendingQueue();
  };

  window.clearSideFilters = () => {
    state.filters.shop = "";
    state.filters.quick = "all";
    state.filters.q = "";
    $("shopFilter").value = "";
    $("searchInput").value = "";
    renderQuickPills();
    renderRail();
    if (state.mode === "pending") renderPendingQueue();
    else if (state.mode === "catalog") renderCatalogTable();
  };

  window.togglePendingFbForm = (cKey) => {
    state.openPendingCardKey = cKey;
    renderPendingQueue();
  };

  window.submitPendingCardFb = async (cKey, safeId) => {
    const allCards = (state.overview && state.overview.all_cards) || [];
    const c = allCards.find((x) => (x.silence_key || `${x.shop_label}|${x.parent_asin}|${x.card_type}|${x.card_id}`) === cKey);
    if (!c) return;
    const status = $(`pfbStatus_${safeId}`).value;
    const operator = $(`pfbOp_${safeId}`).value;
    const before_after = $(`pfbBA_${safeId}`).value.trim();
    const feedback = $(`pfbTxt_${safeId}`).value.trim();
    const tags = Array.from($(`pfbTags_${safeId}`).querySelectorAll(".tag-chip.on")).map((el) => el.textContent.trim());
    const btn = $(`pfbSub_${safeId}`);
    btn.disabled = true;
    btn.textContent = "⏳ 提交同步中...";
    try {
      const res = await fetch("/api/card/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          shop_label: c.shop_label, parent_asin: c.parent_asin,
          card_type: c.card_type, target_object: c.target_object,
          feishu_record_id: c.feishu_record_id || "",
          status, operator, action_tags: tags, before_after, feedback, card_obj: c,
        }),
      });
      const j = await res.json();
      if (!j.ok) {
        showToast("❌ 提交失败：" + (j.error || "未知错误"));
        btn.disabled = false;
        btn.textContent = "💾 提交并同步飞书";
        return;
      }
      c.wb_feedback = {
        status, operator, action_tags: tags, before_after, feedback,
        timestamp: (j.entry && j.entry.timestamp) || "",
        silence_until: (j.entry && j.entry.silence_until) || "",
        feishu_synced: !!(j.entry && j.entry.feishu_synced),
      };
      if (j.listing && c.listing_key) {
        state.detailCache[c.listing_key] = j.listing;
      }
      if (j.entry && state.overview.recent_audit_log) {
        state.overview.recent_audit_log.unshift(j.entry);
      }
      state.openPendingCardKey = null;
      showToast(`✅ 动作已记录，${j.entry && j.entry.feishu_synced ? "已实时同步飞书台账！" : "本地已留痕"}`);
      renderPendingQueue();
    } catch (e) {
      showToast("❌ 网络错误：" + e.message);
      btn.disabled = false;
      btn.textContent = "💾 提交并同步飞书";
    }
  };

  window.filterByOwner = (ow) => {
    state.filters.owner = ow;
    $("ownerFilter").value = ow;
    renderQuickPills();
    renderRail();
    renderCatalogTable();
  };
  window.filterByShop = (sh) => {
    state.filters.shop = sh;
    $("shopFilter").value = sh;
    renderQuickPills();
    renderRail();
    renderCatalogTable();
  };

  async function loadOverview() {
    const res = await fetch("/api/overview");
    state.overview = await res.json();
    const m = state.overview.meta;
    $("topMetaPill").textContent = `${m.anchor_date} · ${m.total_listings}款`;
    if ($("railLanTxt")) $("railLanTxt").textContent = m.lan_url.replace("http://", "");
    $("lnkFeishuCards").href = m.feishu_urls.cards_table;
    $("lnkFeishuProfile").href = m.feishu_urls.profile_table;
    $("lnkFeishuPlaybook").href = m.feishu_urls.playbook_table;
    renderQuickPills();
    renderRail();

    // Deep-link routing: support `#listing/28-US/B0HQH6FT1G`, `?shop=28-US&asin=B0HQH6FT1G`, or `#pending`
    const qs = new URLSearchParams(window.location.search);
    const qShop = qs.get("shop"), qAsin = qs.get("asin");
    if (qShop && qAsin) {
      openListing(`${qShop}|${qAsin}`);
    } else if (window.location.hash.startsWith("#listing/")) {
      const parts = window.location.hash.slice("#listing/".length).split("/");
      if (parts.length >= 2) openListing(`${decodeURIComponent(parts[0])}|${decodeURIComponent(parts[1])}`);
      else renderOverview();
    } else if (window.location.hash === "#pending") {
      renderPendingQueue();
    } else if (window.location.hash === "#catalog") {
      renderCatalogTable();
    } else if (window.location.hash === "#kwlib") {
      renderKwLibHub();
    } else {
      renderOverview();
    }
  }

  // Event bindings
  $("btnBrandHome").onclick = () => { history.replaceState(null, "", "#overview"); renderOverview(); };
  $("navOverview").onclick = () => { history.replaceState(null, "", "#overview"); renderOverview(); };
  $("navPending").onclick = () => { history.replaceState(null, "", "#pending"); renderPendingQueue(); };
  $("navCatalog").onclick = () => { history.replaceState(null, "", "#catalog"); renderCatalogTable(); };
  if ($("navKwLib")) $("navKwLib").onclick = () => { history.replaceState(null, "", "#kwlib"); renderKwLibHub(); };
  $("navListing").onclick = () => { if (state.selectedKey) openListing(state.selectedKey); };
  $("btnRailPending").onclick = () => window.openPendingFromRail();

  $("searchInput").oninput = (e) => {
    state.filters.q = e.target.value;
    renderQuickPills();
    renderRail();
    if (state.mode === "catalog") renderCatalogTable();
    else if (state.mode === "pending") renderPendingQueue();
  };
  $("ownerFilter").onchange = (e) => {
    state.filters.owner = e.target.value;
    renderQuickPills();
    renderRail();
    if (state.mode === "catalog") renderCatalogTable();
    else if (state.mode === "pending") renderPendingQueue();
  };
  $("shopFilter").onchange = (e) => {
    state.filters.shop = e.target.value;
    renderQuickPills();
    renderRail();
    if (state.mode === "catalog") renderCatalogTable();
    else if (state.mode === "pending") renderPendingQueue();
  };
  $("sortSelect").onchange = (e) => {
    state.filters.sort = e.target.value;
    renderRail();
    if (state.mode === "catalog") renderCatalogTable();
  };

  $("btnRebuild").onclick = async () => {
    $("btnRebuild").textContent = "⏳ 刷新中...";
    try {
      const r = await fetch("/api/rebuild", { method: "POST" });
      const d = await r.json();
      if (d.ok) {
        state.detailCache = {};
        await loadOverview();
        if (state.mode === "listing" && state.selectedKey) await openListing(state.selectedKey);
        showToast(`数据已刷新（锚点 ${d.meta.anchor_date} · ${d.meta.total_listings} 款 · 耗时 ${d.meta.build_sec}s）`);
      } else {
        showToast("刷新失败：" + (d.error || "未知错误"));
      }
    } catch (e) {
      showToast("刷新失败：" + e.message);
    } finally {
      $("btnRebuild").textContent = "🔄 刷新数据";
    }
  };

  loadOverview().catch((e) => {
    $("viewRoot").innerHTML = `<div class="empty-state">初始化失败：${esc(e.message)}</div>`;
  });
})();
