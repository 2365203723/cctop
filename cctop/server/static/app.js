// cctop 仪表盘前端 —— 零构建,原生 JS + Chart.js
let currentDays = 0;
let trendChart = null;

const fmt = n => (n || 0).toLocaleString();
const fmt$ = n => '$' + (n || 0).toFixed(4);

async function getJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(url + ' -> ' + r.status);
  return r.json();
}

function renderStatbar(summary, recon) {
  const t = summary.total;
  const tokens = t.input + t.output + t.cache_write + t.cache_read;
  const ratio = recon && recon.effective_ratio;
  const ratioCls = ratio == null ? '' : (ratio > 1.5 ? 'warn' : 'good');
  const cells = [
    ['调用次数', fmt(t.calls), ''],
    ['总 Token', fmt(tokens), 'accent'],
    ['本地估算成本', fmt$(t.cost), ''],
    ['有效倍率', ratio == null ? '—' : ratio.toFixed(2) + 'x', ratioCls],
    ['倍率(配置)', (summary.multiplier || 1).toFixed(2) + 'x', ''],
  ];
  document.getElementById('statbar').innerHTML = cells.map(
    ([l, v, c]) => `<div class="stat"><div class="label">${l}</div>
      <div class="value ${c}">${v}</div></div>`).join('');
}

function renderModelTable(summary) {
  const rows = Object.entries(summary.by_model)
    .sort((a, b) => b[1].cost - a[1].cost);
  const tb = document.querySelector('#modelTable tbody');
  tb.innerHTML = rows.map(([m, v]) => `<tr>
    <td>${m.replace('claude-', '')}</td><td>${fmt(v.calls)}</td>
    <td>${fmt(v.input)}</td><td>${fmt(v.output)}</td>
    <td>${fmt(v.cache_read)}</td><td>${(v.cost || 0).toFixed(4)}</td></tr>`).join('')
    || '<tr><td colspan="6">暂无数据</td></tr>';
}

function renderTrend(trend) {
  const labels = trend.series.map(s => s.day);
  const tokens = trend.series.map(s => s.tokens);
  const cost = trend.series.map(s => s.cost);
  const ctx = document.getElementById('trendChart');
  if (trendChart) trendChart.destroy();
  trendChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [
        { label: 'Token', data: tokens, yAxisID: 'y', borderColor: '#6ea8fe',
          backgroundColor: 'rgba(110,168,254,.1)', fill: true, tension: .3, pointRadius: 2 },
        { label: '成本$', data: cost, yAxisID: 'y1', borderColor: '#5bd6a0',
          tension: .3, pointRadius: 2 },
      ],
    },
    options: {
      responsive: true,
      plugins: { legend: { labels: { color: '#8b91a0' } } },
      scales: {
        x: { ticks: { color: '#8b91a0' }, grid: { color: '#232733' } },
        y: { position: 'left', ticks: { color: '#6ea8fe' }, grid: { color: '#232733' } },
        y1: { position: 'right', ticks: { color: '#5bd6a0' }, grid: { drawOnChartArea: false } },
      },
    },
  });
}

function renderReconcile(r) {
  const box = document.getElementById('reconcileBox');
  if (r.error || r.effective_ratio == null) {
    box.innerHTML = `<div style="color:var(--muted)">${r.note || r.error || '数据不足'}</div>`;
  } else {
    const cls = r.effective_ratio > 1.5 ? 'warn' : 'good';
    box.innerHTML = `<div class="reconcile-big value ${cls}"
        style="color:var(--${cls === 'warn' ? 'warn' : 'good'})">${r.effective_ratio.toFixed(2)}x</div>
      <div class="row"><span>中转站实扣增量</span><span>${fmt$(r.relay_delta_usd)}</span></div>
      <div class="row"><span>本地官方价估算</span><span>${fmt$(r.local_cost_usd)}</span></div>
      <div class="row"><span>窗口</span><span>${r.window_start_day} → ${r.window_end_day}</span></div>`;
  }
  const alerts = (r.alerts || []);
  document.getElementById('alerts').innerHTML = alerts.map(
    a => `<div class="alert">⚠ ${a}</div>`).join('');
}

function renderBalance(bal) {
  const box = document.getElementById('balanceBox');
  if (!bal.sites || !bal.sites.length) {
    box.innerHTML = '<div style="color:var(--muted)">未配置中转站</div>';
    return;
  }
  box.innerHTML = bal.sites.map(s => {
    if (s.error) return `<div class="row"><span>${s.name}</span><span style="color:var(--bad)">查询失败</span></div>`;
    let rows = `<div class="row"><span><b>${s.name}</b></span><span></span></div>
      <div class="row"><span>累计已消耗</span><span>${fmt$(s.used_usd)}</span></div>`;
    if (s.remaining_usd != null)
      rows += `<div class="row"><span>剩余</span><span style="color:var(--good)">${fmt$(s.remaining_usd)}</span></div>`;
    else
      rows += `<div class="row"><span>剩余</span><span style="color:var(--muted)">未设硬限额</span></div>`;
    return rows;
  }).join('');
}

async function load() {
  try {
    const [summary, trend, recon, bal] = await Promise.all([
      getJSON('/api/summary?days=' + currentDays),
      getJSON('/api/trend?days=' + (currentDays || 30)),
      getJSON('/api/reconcile?days=' + (currentDays || 7)),
      getJSON('/api/balance'),
    ]);
    renderStatbar(summary, recon);
    renderModelTable(summary);
    renderTrend(trend);
    renderReconcile(recon);
    renderBalance(bal);
  } catch (e) {
    document.getElementById('alerts').innerHTML =
      `<div class="alert">加载失败: ${e.message}</div>`;
  }
}

document.getElementById('rangeCtrl').addEventListener('click', e => {
  if (e.target.tagName !== 'BUTTON') return;
  document.querySelectorAll('#rangeCtrl button').forEach(b => b.classList.remove('active'));
  e.target.classList.add('active');
  currentDays = parseInt(e.target.dataset.days, 10);
  load();
});

load();
setInterval(load, 30000);  // 30s 自动刷新
