(function () {
  'use strict';
  const App = window.App;

  function draw(data) {
    const wrap = document.getElementById('chart-wrap');
    const stage = document.getElementById('chart');
    const tip = document.getElementById('chart-tooltip');
    if (!wrap || !stage || !data) return;
    const width = Math.max(280, Math.round(wrap.clientWidth || 720));
    const narrow = width < 580;
    const height = narrow ? 332 : 376;
    const m = narrow ? { top: 24, right: 16, bottom: 54, left: 42 } : { top: 25, right: 24, bottom: 58, left: 55 };
    const iw = width - m.left - m.right;
    const ih = height - m.top - m.bottom;
    const maxAttempts = data.max_attempts || 1;
    const xOf = (a) => maxAttempts <= 1 ? m.left + iw / 2 : m.left + ((a - 1) / (maxAttempts - 1)) * iw;
    const yOf = (p) => m.top + (1 - p) * ih;
    const parts = [];

    [0, 0.25, 0.5, 0.75, 1].forEach((level) => {
      const y = yOf(level);
      parts.push(`<line x1="${m.left}" y1="${y}" x2="${width - m.right}" y2="${y}" stroke="#e1dbd0" stroke-width="1"/>`);
      parts.push(`<text x="${m.left - 9}" y="${y + 4}" text-anchor="end" font-size="11" fill="#676275">${Math.round(level * 100)}%</text>`);
    });
    const ty = yOf(data.threshold_percent / 100);
    parts.push(`<line x1="${m.left}" y1="${ty}" x2="${width - m.right}" y2="${ty}" stroke="#c93630" stroke-width="1.5" stroke-dasharray="5 5" opacity=".8"/>`);
    parts.push(`<text x="${width - m.right}" y="${ty - 7}" text-anchor="end" font-size="10.5" font-weight="600" fill="#a52a24">порог ${data.threshold_percent}%</text>`);

    const step = maxAttempts <= 10 ? 1 : Math.ceil(maxAttempts / 9);
    for (let k = 1; k <= maxAttempts; k += 1) {
      if (k !== 1 && k !== maxAttempts && k % step !== 0) continue;
      const x = xOf(k);
      parts.push(`<line x1="${x}" y1="${height - m.bottom}" x2="${x}" y2="${height - m.bottom + 5}" stroke="#b9b0a2" stroke-width="1"/>`);
      parts.push(`<text x="${x}" y="${height - m.bottom + 21}" text-anchor="middle" font-size="11.5" fill="#676275">${k}</text>`);
    }
    parts.push(`<text x="${m.left + iw / 2}" y="${height - 9}" text-anchor="middle" font-size="11.5" font-weight="600" fill="#676275">${App.esc(data.x_label || 'Номер попытки')}</text>`);
    parts.push(`<text x="13" y="${m.top + ih / 2}" text-anchor="middle" font-size="11" fill="#676275" transform="rotate(-90 13 ${m.top + ih / 2})">${App.esc(data.y_label || 'Доля верных, %')}</text>`);

    (data.block_series || []).forEach((series) => {
      const pts = series.points || [];
      if (pts.length > 1) {
        const d = pts.map((p, i) => `${i ? 'L' : 'M'}${xOf(p.attempt).toFixed(1)} ${yOf(p.pct).toFixed(1)}`).join(' ');
        parts.push(`<path d="${d}" fill="none" stroke="#bdb4a5" stroke-width="1.4" opacity=".82" stroke-linejoin="round" stroke-linecap="round"/>`);
      }
      pts.forEach((p) => {
        const label = `${series.label} · попытка ${p.attempt}: ${p.correct} из ${p.total} (${p.percent}%)`;
        parts.push(`<circle cx="${xOf(p.attempt).toFixed(1)}" cy="${yOf(p.pct).toFixed(1)}" r="3.7" fill="${App.scoreColor(p.pct)}" stroke="#fcfaf5" stroke-width="1.5"><title>${App.esc(label)}</title></circle>`);
      });
    });

    const avgPoints = data.average_series || [];
    if (avgPoints.length > 1) {
      const d = avgPoints.map((p, i) => `${i ? 'L' : 'M'}${xOf(p.attempt).toFixed(1)} ${yOf(p.pct).toFixed(1)}`).join(' ');
      parts.push(`<path d="${d}" fill="none" stroke="#1b1a27" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/>`);
    }
    const lookup = {};
    avgPoints.forEach((p) => {
      const x = xOf(p.attempt); const y = yOf(p.pct); const color = App.scoreColor(p.pct);
      const label = `Попытка ${p.attempt}: средний балл ${p.percent}%, ${App.absWord(p.count)}: ${p.count}.`;
      lookup[p.attempt] = { x, y, p, width };
      parts.push(`<g class="avg-point" tabindex="0" role="img" aria-label="${App.esc(label)}" data-k="${p.attempt}" transform="translate(${x.toFixed(1)} ${y.toFixed(1)})">` +
        `<circle class="avg-halo" r="14" fill="${color}" opacity=".16"/><circle class="avg-hit" r="18"/><circle class="avg-dot" r="6.6" fill="${color}" stroke="#fcfaf5" stroke-width="2.4"/></g>`);
    });
    stage.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="График успеваемости: доля верных ответов по номеру попытки">${parts.join('')}</svg>`;
    if (tip) { tip.hidden = true; tip.classList.remove('is-below'); }

    function hide() { if (tip) { tip.hidden = true; tip.classList.remove('is-below'); } }
    function show(item) {
      if (!tip) return;
      tip.innerHTML = `<strong>Попытка ${item.p.attempt}</strong><span class="tt-main">Средний балл: ${item.p.percent}%</span><span>Абзацев в попытке: ${item.p.count} из 6</span>`;
      tip.style.left = Math.max(96, Math.min(item.width - 96, item.x)) + 'px';
      tip.style.top = item.y + 'px';
      tip.classList.toggle('is-below', item.y < 92);
      tip.hidden = false;
    }
    stage.querySelectorAll('.avg-point').forEach((node) => {
      const item = lookup[Number(node.getAttribute('data-k'))]; if (!item) return;
      node.addEventListener('pointerenter', () => show(item)); node.addEventListener('pointerleave', hide);
      node.addEventListener('focus', () => show(item)); node.addEventListener('blur', hide); node.addEventListener('click', () => show(item));
    });
  }

  App.charts = { draw };
})();
