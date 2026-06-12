// ============== utilities ==============
const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => Array.from(root.querySelectorAll(s));
const fmt = (n, d = 2) => (n == null ? "--" : Number(n).toFixed(d));
const fmtTs = (s) => {
  if (!s) return "--";
  const d = new Date(s);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
};
const pad = (n) => String(n).padStart(2, "0");

async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
  const body = opts.body && typeof opts.body !== "string" ? JSON.stringify(opts.body) : opts.body;
  const res = await fetch(path, { ...opts, headers, body });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status} ${path}: ${text}`);
  }
  return res.status === 204 ? null : res.json();
}

// ============== status (顶部价格) ==============
async function loadStatus() {
  try {
    const s = await api("/api/status");
    if (s.last_tick) {
      $("#price-val").textContent = fmt(s.last_tick.price);
      $("#price-meta").textContent = `${s.last_tick.source} · ${fmtTs(s.last_tick.ts)}`;
    } else {
      $("#price-val").textContent = "--";
      $("#price-meta").textContent = "等待首次拉取...";
    }
  } catch (e) {
    $("#price-meta").textContent = "状态获取失败";
    console.error(e);
  }
}

// ============== 走势图 ==============
let chart = null;
let currentRange = "1d";

function ensureChart() {
  if (!chart) {
    chart = echarts.init($("#echart"));
    window.addEventListener("resize", () => chart.resize());
  }
  return chart;
}

async function loadChart(range = currentRange) {
  currentRange = range;
  const data = await api(`/api/prices?range=${range}`);
  const c = ensureChart();
  const points = data.points;
  const xs = points.map((p) => p.ts);
  const ys = points.map((p) => p.price);

  if (points.length >= 2) {
    const first = points[0].price;
    const last = points[points.length - 1].price;
    const high = Math.max(...ys);
    const low = Math.min(...ys);
    const changePct = ((last - first) / first) * 100;
    const sign = changePct >= 0 ? "+" : "";
    const el = $("#price-change");
    el.textContent = `${sign}${changePct.toFixed(2)}% (${range})`;
    el.className = "change " + (changePct >= 0 ? "up" : "down");
    $("#chart-meta").textContent = `${points.length} 个点 · 区间 ${low.toFixed(2)} ~ ${high.toFixed(2)}`;
  } else {
    $("#chart-meta").textContent = "数据点不足";
  }

  c.setOption({
    grid: { left: 50, right: 20, top: 20, bottom: 40 },
    tooltip: {
      trigger: "axis",
      formatter: (params) => {
        const p = params[0];
        return `${fmtTs(p.value[0])}<br/><b>${fmt(p.value[1])}</b> 元/克`;
      },
    },
    xAxis: {
      type: "time",
      axisLabel: { fontSize: 11, color: "#888" },
    },
    yAxis: {
      type: "value",
      scale: true,
      axisLabel: { fontSize: 11, color: "#888", formatter: (v) => v.toFixed(0) },
      splitLine: { lineStyle: { color: "#f0f0f0" } },
    },
    series: [
      {
        type: "line",
        showSymbol: false,
        smooth: true,
        lineStyle: { color: "#c8a85c", width: 2 },
        areaStyle: {
          color: {
            type: "linear", x: 0, y: 0, x2: 0, y2: 1,
            colorStops: [
              { offset: 0, color: "rgba(200, 168, 92, 0.3)" },
              { offset: 1, color: "rgba(200, 168, 92, 0.02)" },
            ],
          },
        },
        data: points.map((p) => [p.ts, p.price]),
      },
    ],
  });
}

// ============== tabs ==============
$$(".tabs button").forEach((btn) =>
  btn.addEventListener("click", () => {
    const name = btn.dataset.tab;
    $$(".tabs button").forEach((b) => b.classList.toggle("active", b === btn));
    $$(".tab").forEach((t) => t.classList.toggle("active", t.id === `tab-${name}`));
    if (name === "chart") {
      loadChart();
      setTimeout(() => chart && chart.resize(), 0);
    } else if (name === "rules") loadRules();
    else if (name === "positions") loadPositions();
    else if (name === "alerts") loadAlerts();
  })
);

$$(".range-buttons button").forEach((btn) =>
  btn.addEventListener("click", () => {
    $$(".range-buttons button").forEach((b) => b.classList.toggle("active", b === btn));
    loadChart(btn.dataset.range);
  })
);

// ============== rules ==============
const RULE_TYPE_LABEL = {
  threshold: "阈值",
  change_rate: "涨跌幅",
  cost_based: "成本止盈止损",
  daily_report: "每日播报",
};

function describeParams(type, params) {
  if (type === "threshold") {
    const parts = [];
    if (params.above != null) parts.push(`≥ ${params.above}`);
    if (params.below != null) parts.push(`≤ ${params.below}`);
    return parts.join(" 或 ");
  }
  if (type === "change_rate") {
    const dir = { both: "涨跌", up: "上涨", down: "下跌" }[params.direction || "both"];
    return `${params.window_min}分钟内${dir} ≥ ${params.threshold_pct}%`;
  }
  if (type === "cost_based") {
    const parts = [];
    if (params.take_profit_pct != null) parts.push(`止盈 +${params.take_profit_pct}%`);
    if (params.stop_loss_pct != null) parts.push(`止损 -${params.stop_loss_pct}%`);
    return parts.join(" / ");
  }
  if (type === "daily_report") return `cron: ${params.cron}`;
  return JSON.stringify(params);
}

async function loadRules() {
  const rules = await api("/api/rules");
  const tbody = $("#rules-table tbody");
  tbody.innerHTML = "";
  if (!rules.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="muted" style="text-align:center;padding:24px">还没有规则，点右上角添加</td></tr>`;
    return;
  }
  for (const r of rules) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${escape(r.name)}</td>
      <td><span class="badge">${RULE_TYPE_LABEL[r.type] || r.type}</span></td>
      <td>${escape(describeParams(r.type, r.params))}</td>
      <td>${Math.round(r.cooldown_sec / 60)} 分钟</td>
      <td><input type="checkbox" data-id="${r.id}" class="rule-toggle" ${r.enabled ? "checked" : ""} /></td>
      <td class="muted">${r.last_fired_at ? fmtTs(r.last_fired_at) : "从未"}</td>
      <td><button class="danger" data-id="${r.id}" data-act="del">删除</button></td>
    `;
    tbody.appendChild(tr);
  }
  $$("#rules-table .rule-toggle").forEach((el) =>
    el.addEventListener("change", async (e) => {
      const id = e.target.dataset.id;
      try {
        await api(`/api/rules/${id}`, { method: "PATCH", body: { enabled: e.target.checked } });
      } catch (err) {
        alert("修改失败：" + err.message);
        loadRules();
      }
    })
  );
  $$("#rules-table button[data-act=del]").forEach((el) =>
    el.addEventListener("click", async () => {
      if (!confirm("确定删除这条规则？")) return;
      await api(`/api/rules/${el.dataset.id}`, { method: "DELETE" });
      loadRules();
    })
  );
}

// 规则添加弹窗
$("#rule-add-btn").addEventListener("click", () => {
  $("#rule-form").reset();
  switchRuleType("threshold");
  $("#rule-modal").showModal();
});
$("#rule-type").addEventListener("change", (e) => switchRuleType(e.target.value));
function switchRuleType(t) {
  $$("#rule-form fieldset").forEach((fs) => (fs.hidden = fs.dataset.for !== t));
}

$("#rule-form").addEventListener("submit", async (e) => {
  // method="dialog" 时 Submitter == 关闭按钮的 value
  const submitter = e.submitter;
  if (submitter && submitter.value === "cancel") return;
  e.preventDefault();
  const fd = new FormData(e.target);
  const type = fd.get("type");
  const payload = {
    name: fd.get("name"),
    type,
    cooldown_sec: parseInt(fd.get("cooldown_sec") || "1800", 10),
    params: {},
  };
  const num = (k) => {
    const v = fd.get(k);
    return v === "" || v == null ? null : parseFloat(v);
  };
  if (type === "threshold") {
    if (num("above") != null) payload.params.above = num("above");
    if (num("below") != null) payload.params.below = num("below");
  } else if (type === "change_rate") {
    payload.params.window_min = parseInt(fd.get("window_min"), 10);
    payload.params.threshold_pct = parseFloat(fd.get("threshold_pct"));
    payload.params.direction = fd.get("direction") || "both";
  } else if (type === "cost_based") {
    if (num("take_profit_pct") != null) payload.params.take_profit_pct = num("take_profit_pct");
    if (num("stop_loss_pct") != null) payload.params.stop_loss_pct = num("stop_loss_pct");
  } else if (type === "daily_report") {
    payload.params.cron = fd.get("cron");
  }
  try {
    await api("/api/rules", { method: "POST", body: payload });
    $("#rule-modal").close();
    loadRules();
  } catch (err) {
    alert("保存失败：" + err.message);
  }
});

// ============== positions ==============
let lastPrice = null;

async function loadPositions() {
  // 顺手刷新当前价
  try {
    const s = await api("/api/status");
    lastPrice = s.last_tick ? s.last_tick.price : null;
  } catch {}

  const list = await api("/api/positions");
  const tbody = $("#positions-table tbody");
  tbody.innerHTML = "";
  if (!list.length) {
    tbody.innerHTML = `<tr><td colspan="8" class="muted" style="text-align:center;padding:24px">还没有持仓，点右上角添加</td></tr>`;
    $("#pos-summary").textContent = "";
    return;
  }
  let totalW = 0, totalCost = 0;
  for (const p of list) {
    const cost = p.buy_price * p.weight_gram;
    totalW += p.weight_gram;
    totalCost += cost;
    const market = lastPrice ? lastPrice * p.weight_gram : null;
    const pnl = market != null ? market - cost : null;
    const pnlPct = market != null ? (pnl / cost) * 100 : null;
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${p.buy_time}</td>
      <td>${fmt(p.buy_price)}</td>
      <td>${fmt(p.weight_gram)}</td>
      <td>${fmt(cost)}</td>
      <td>${market != null ? fmt(market) : "--"}</td>
      <td class="${pnl == null ? "" : pnl >= 0 ? "pnl-up" : "pnl-down"}">${
        pnl == null ? "--" : `${pnl >= 0 ? "+" : ""}${fmt(pnl)} (${pnlPct.toFixed(2)}%)`
      }</td>
      <td class="muted">${escape(p.note || "")}</td>
      <td><button class="danger" data-id="${p.id}">删除</button></td>
    `;
    tbody.appendChild(tr);
  }
  $$("#positions-table button[data-id]").forEach((el) =>
    el.addEventListener("click", async () => {
      if (!confirm("确定删除这条持仓？")) return;
      await api(`/api/positions/${el.dataset.id}`, { method: "DELETE" });
      loadPositions();
    })
  );

  const avg = totalCost / totalW;
  const market = lastPrice ? lastPrice * totalW : null;
  const pnl = market != null ? market - totalCost : null;
  const pnlPct = market != null ? (pnl / totalCost) * 100 : null;
  $("#pos-summary").textContent =
    `合计 ${totalW.toFixed(2)}g · 均价 ${avg.toFixed(2)} · 总成本 ${totalCost.toFixed(2)} 元` +
    (pnl != null
      ? ` · 当前市值 ${market.toFixed(2)} · 浮盈 ${pnl >= 0 ? "+" : ""}${pnl.toFixed(2)} 元 (${pnlPct.toFixed(2)}%)`
      : "");
}

$("#pos-add-btn").addEventListener("click", () => {
  $("#pos-form").reset();
  $('input[name=buy_time]', $("#pos-form")).valueAsDate = new Date();
  $("#pos-modal").showModal();
});

$("#pos-form").addEventListener("submit", async (e) => {
  if (e.submitter && e.submitter.value === "cancel") return;
  e.preventDefault();
  const fd = new FormData(e.target);
  const payload = {
    buy_price: parseFloat(fd.get("buy_price")),
    weight_gram: parseFloat(fd.get("weight_gram")),
    buy_time: fd.get("buy_time") || null,
    note: fd.get("note") || "",
  };
  try {
    await api("/api/positions", { method: "POST", body: payload });
    $("#pos-modal").close();
    loadPositions();
  } catch (err) {
    alert("保存失败：" + err.message);
  }
});

// ============== alerts ==============
async function loadAlerts() {
  const list = await api("/api/alerts?limit=100");
  const tbody = $("#alerts-table tbody");
  tbody.innerHTML = "";
  if (!list.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="muted" style="text-align:center;padding:24px">暂无推送记录</td></tr>`;
    return;
  }
  for (const a of list) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td class="muted">${fmtTs(a.sent_at)}</td>
      <td>${escape(a.rule_name)}</td>
      <td><span class="badge">${RULE_TYPE_LABEL[a.rule_type] || a.rule_type}</span></td>
      <td>${fmt(a.price_cny)}</td>
      <td><span class="badge ${a.status}">${a.status === "sent" ? "已发送" : "失败"}</span></td>
      <td style="max-width:400px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${escape(a.message)}">${escape(
        a.message.split("\n").slice(0, 2).join(" · ")
      )}</td>
    `;
    tbody.appendChild(tr);
  }
}
$("#alerts-refresh").addEventListener("click", loadAlerts);

// ============== escape & init ==============
function escape(s) {
  return String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]
  );
}

(async function init() {
  await loadStatus();
  await loadChart();
  setInterval(loadStatus, 15000);  // 顶部价格 15 秒刷一次
})();
