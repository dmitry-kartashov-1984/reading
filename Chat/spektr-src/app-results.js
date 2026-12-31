(function () {
  'use strict';
  const K = window.SpektrApp;
  const DATA = window.SPEKTR;

  let chartObserver = null;
  let chartResizeHandler = null;
  let chartResizeTimer = null;
  let chartPoints = [];

  function attemptAverage(stats, attemptNo) {
    const values = [];
    stats.perBlock.forEach(function (item) {
      const found = item.history.find(function (entry) { return entry.attempt === attemptNo; });
      if (found) values.push(found.pct);
    });
    if (!values.length) return { avg: null, count: 0 };
    return {
      avg: values.reduce(function (sum, value) { return sum + value; }, 0) / values.length,
      count: values.length
    };
  }

  function heatmapHTML(stats, selected) {
    const paragraphs = K.paragraphs.map(function (paragraph) {
      const blocks = paragraph.blocks.map(function (block) {
        const entry = K.byId[block.id];
        const history = K.historyOf(block.id);
        const current = K.attemptOf(block.id, selected);
        const style = current
          ? ' style="--sc:' + K.scoreColor(current.pct) + ';--tint:' + K.tintColor(current.pct) + '"'
          : '';
        const pips = history.map(function (item) {
          return '<i class="history-pip' + (item.attempt === selected ? ' is-current' : '') + '" style="--c:' + K.scoreColor(item.pct) + '" title="Попытка ' + item.attempt + ': ' + item.correct + ' из ' + item.total + '"></i>';
        }).join('');
        const historyLabel = 'Все попытки: ' + history.map(function (item) { return item.correct + ' из ' + item.total; }).join(', ');
        const scoreText = current
          ? current.correct + ' из ' + current.total + ' верных · ' + K.fmtPct(current.pct) + '%'
          : 'В этой попытке абзац не отвечался';

        return '<article class="heat-block' + (current ? '' : ' is-missing') + '" data-block="' + block.id + '"' + style + '>' +
          '<div class="heat-block-head">' +
            '<span class="heat-label">Абзац ' + entry.num + ' · ' + entry.kicker.name + '</span>' +
            '<span class="heat-history" role="img" aria-label="' + K.esc(historyLabel) + '">' + pips + '</span>' +
          '</div>' +
          '<p>' + K.esc(block.text) + '</p>' +
          '<div class="heat-block-foot"><span class="heat-score">' + scoreText + '</span><span>Попытка ' + selected + '</span></div>' +
        '</article>';
      }).join('');

      return '<div class="heat-paragraph">' +
        '<div class="heat-par-head"><span class="heat-par-num">§ ' + paragraph.num + '</span><h3>' + K.esc(paragraph.title) + '</h3></div>' +
        '<div class="heat-grid">' + blocks + '</div>' +
      '</div>';
    }).join('');

    return paragraphs;
  }

  function blockSummaryHTML(stats) {
    const groups = K.paragraphs.map(function (paragraph) {
      const rows = paragraph.blocks.map(function (block) {
        const entry = K.byId[block.id];
        const item = stats.perBlock.find(function (record) { return record.entry.block.id === block.id; });
        const history = item ? item.history : [];
        const last = item ? item.last : null;
        const sequence = history.length
          ? history.map(function (entryAttempt) {
              return '<span class="seq-pill" style="--c:' + K.scoreColor(entryAttempt.pct) + ';--tint:' + K.tintColor(entryAttempt.pct, 0.2) + '"><i></i>' + entryAttempt.correct + '/' + entryAttempt.total + '</span>';
            }).join('<span class="seq-arrow" aria-hidden="true">→</span>')
          : '<span class="soft-note">Нет попыток</span>';
        const lastPercent = last ? K.fmtPct(last.pct) : 0;
        const passed = !!last && last.correct >= K.CFG.passCorrect;

        return '<div class="summary-row">' +
          '<div class="summary-main">' +
            '<span class="summary-name">Абзац ' + entry.num + ' · ' + entry.kicker.name + '</span>' +
            '<div class="summary-seq" aria-label="Попытки по порядку">' + sequence + '</div>' +
          '</div>' +
          '<div class="summary-last"><strong>' + (last ? lastPercent + '%' : '—') + '</strong><span>' + (last ? (passed ? 'порог пройден' : 'ниже порога') : 'нет данных') + '</span></div>' +
        '</div>';
      }).join('');
      return '<div class="summary-group"><h3><span>§ ' + paragraph.num + '</span>' + K.esc(paragraph.title) + '</h3>' + rows + '</div>';
    }).join('');
    return groups;
  }

  K.views.finish = function () {
    const stats = K.computeStats();
    const selected = Math.max(1, Math.min(stats.maxAttempts, Number(K.state.selectedAttempt) || 1));
    const selectedAvg = attemptAverage(stats, selected);
    const selectedAvgText = selectedAvg.avg === null ? '—' : K.fmtPct(selectedAvg.avg) + '%';
    const missingInAttempt = K.blocks.length - selectedAvg.count;
    const selectedSummary = 'Попытка <strong>' + selected + '</strong>: средний результат — <strong>' + selectedAvgText + '</strong>. ' +
      (missingInAttempt > 0
        ? 'В этой итерации есть результат у <strong>' + selectedAvg.count + ' из ' + K.blocks.length + '</strong> абзацев; у остальных ячейка заштрихована.'
        : 'В этой итерации участвуют все <strong>' + K.blocks.length + '</strong> абзацев.');

    const tabs = [];
    for (let k = 1; k <= stats.maxAttempts; k += 1) {
      const average = attemptAverage(stats, k);
      tabs.push('<button class="attempt-tab" type="button" data-action="select-attempt" data-attempt="' + k + '" aria-pressed="' + (k === selected ? 'true' : 'false') + '">Попытка ' + k + ' <small>' + (average.avg === null ? '—' : K.fmtPct(average.avg) + '%') + '</small></button>');
    }

    const tableRows = stats.attempts.map(function (item) {
      return '<tr>' +
        '<td>§ ' + item.paragraphNum + ', абзац ' + item.blockNum + '</td>' +
        '<td>' + (item.stage === 'final' ? 'Контрольный круг' : 'Глава') + '</td>' +
        '<td class="num">' + item.attempt + '</td>' +
        '<td class="num">' + item.correct + ' из ' + item.total + '</td>' +
        '<td class="num"><span class="cell-dot" style="--c:' + K.scoreColor(item.pct) + '"></span>' + K.fmtPct(item.pct) + '%</td>' +
      '</tr>';
    }).join('');

    const rText = K.fmtR(stats.r);
    const rNote = K.corrInterpretation(stats.r);

    return '<section class="view finish-view">' +
      '<header class="finish-hero">' +
        '<p class="eyebrow">Этап 03 · Результат</p>' +
        '<h1>Глава пройдена.<br>Видно, как вы учились.</h1>' +
        '<p class="lead">Каждый абзац прошёл несколько попыток — и каждая оставила свой цвет. Переключайте итерации на карте, сравнивайте результаты и смотрите, как менялась успеваемость с ростом числа попыток.</p>' +
      '</header>' +

      '<section class="kpi-row" aria-label="Ключевые показатели">' +
        '<article class="kpi-card"><p class="kpi-label">Средний итог</p><p class="kpi-value">' + K.fmtPct(stats.avgLast) + '%</p><p class="kpi-note">средний балл последних попыток всех девяти абзацев</p></article>' +
        '<article class="kpi-card"><p class="kpi-label">У порога</p><p class="kpi-value">' + stats.atThreshold + ' / ' + K.blocks.length + '</p><p class="kpi-note">абзацев с последним результатом не ниже 75%</p></article>' +
        '<article class="kpi-card"><p class="kpi-label">Рост результата</p><p class="kpi-value">' + K.fmtSigned(stats.growth * 100) + ' п.п.</p><p class="kpi-note">разница среднего балла между первой и последней попыткой</p></article>' +
        '<article class="kpi-card"><p class="kpi-label">Дополнительные попытки</p><p class="kpi-value">' + stats.extraAttempts + '</p><p class="kpi-note">всего ' + stats.totalAttempts + ' ' + K.attemptWord(stats.totalAttempts) + ': 18 обязательных и ' + stats.extraAttempts + ' сверх них</p></article>' +
      '</section>' +

      '<section class="panel heatmap-panel" aria-labelledby="heat-title">' +
        '<div class="panel-head">' +
          '<div><p class="panel-kicker">Карта текста</p><h2 id="heat-title">Одна глава — все попытки</h2><p class="panel-desc">Фон каждого абзаца показывает результат выбранной попытки. Переключайте итерации и смотрите, как красный сменяется фиолетовым.</p></div>' +
          '<div class="legend" aria-label="Шкала от красного к фиолетовому: 0, 25, 50, 75 и 100 процентов">' +
            '<div class="legend-bar" aria-hidden="true"></div>' +
            '<div class="legend-labels" aria-hidden="true"><span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span></div>' +
            '<p class="legend-caption"><b>Красный</b> — все ответы неверные, <b>фиолетовый</b> — все верные.</p>' +
          '</div>' +
        '</div>' +
        '<div class="attempt-switcher">' +
          '<span>Показать фон для попытки:</span>' +
          '<div class="attempt-tabs" role="group" aria-label="Выбор итерации">' + tabs.join('') + '</div>' +
        '</div>' +
        '<p class="attempt-summary">' + selectedSummary + '</p>' +
        '<div class="heatmap-text">' + heatmapHTML(stats, selected) + '</div>' +
        '<p class="heat-footnote">Цветные штрихи справа от названия абзаца — все его попытки по порядку; выбранная итерация обведена. Диагональная штриховка означает, что в этой итерации абзац не отвечался: он либо уже прошёл порог раньше, либо его следующая попытка имеет другой номер.</p>' +
      '</section>' +

      '<section class="panel chart-panel" aria-labelledby="chart-title">' +
        '<div class="chart-head">' +
          '<div><p class="panel-kicker">Динамика</p><h2 id="chart-title">Успеваемость против количества попыток</h2><p class="panel-desc">По горизонтали — номер попытки абзаца, по вертикали — доля верных ответов. Тонкие линии — девять абзацев, толстая — средний балл по абзацам, у которых есть эта попытка.</p></div>' +
          '<div class="corr-box"><span class="corr-label">Корреляция Пирсона</span><strong class="corr-value">' + rText + '</strong><span class="corr-text">' + K.esc(rNote) + '</span></div>' +
        '</div>' +
        '<div class="chart-legend" aria-hidden="true"><span><i class="lg-line"></i>Средний балл</span><span><i class="lg-line is-thin"></i>Отдельные абзацы</span><span><i class="lg-line is-dash"></i>Порог 75%</span></div>' +
        '<div class="chart-wrap" id="chart-wrap"><div class="chart-tooltip" id="chart-tooltip" hidden></div><div id="chart"></div></div>' +
        '<p class="chart-caption">Коэффициент корреляции Пирсона связывает номер попытки и долю верных ответов по всем попыткам всех абзацев. Он показывает только тесноту и направление связи в ваших данных и не доказывает, что попытки сами по себе стали причиной результата.</p>' +
        '<details class="data-details"><summary>Показать таблицу всех попыток</summary><div class="table-scroll"><table class="data-table"><caption class="visually-hidden">Все попытки по абзацам</caption><thead><tr><th scope="col">Абзац</th><th scope="col">Этап</th><th scope="col">Попытка</th><th scope="col">Верных</th><th scope="col">Доля</th></tr></thead><tbody>' + tableRows + '</tbody></table></div></details>' +
      '</section>' +

      '<section class="panel summary-panel" aria-labelledby="summary-title">' +
        '<div class="panel-head"><div><p class="panel-kicker">По абзацам</p><h2 id="summary-title">Что получилось в каждой попытке</h2><p class="panel-desc">Цепочка меток показывает результаты попыток слева направо. Последняя метка определяет итог абзаца.</p></div></div>' +
        '<div class="summary-list">' + blockSummaryHTML(stats) + '</div>' +
      '</section>' +

      '<div class="finish-actions">' +
        '<button class="btn btn-primary" type="button" data-action="download-report">Скачать отчёт (JSON)</button>' +
        '<button class="btn btn-secondary" type="button" data-action="ask-reset">Пройти главу заново</button>' +
      '</div>' +
    '</section>';
  };

  /* ---------- Chart ---------- */
  function hideTooltip() {
    const tooltip = document.getElementById('chart-tooltip');
    if (tooltip) {
      tooltip.hidden = true;
      tooltip.classList.remove('is-below');
    }
  }

  function drawChart() {
    const wrap = document.getElementById('chart-wrap');
    const chart = document.getElementById('chart');
    const tooltip = document.getElementById('chart-tooltip');
    if (!wrap || !chart) return;

    const stats = K.computeStats();
    const maxAttempts = stats.maxAttempts;
    const width = Math.max(280, Math.round(wrap.clientWidth || 720));
    const narrow = width < 580;
    const height = narrow ? 332 : 376;
    const margin = narrow
      ? { top: 24, right: 16, bottom: 54, left: 42 }
      : { top: 25, right: 24, bottom: 58, left: 55 };
    const innerWidth = width - margin.left - margin.right;
    const innerHeight = height - margin.top - margin.bottom;

    function xOf(attempt) {
      if (maxAttempts <= 1) return margin.left + innerWidth / 2;
      return margin.left + ((attempt - 1) / (maxAttempts - 1)) * innerWidth;
    }
    function yOf(pct) {
      return margin.top + (1 - pct) * innerHeight;
    }

    const parts = [];
    const gridLevels = [0, 0.25, 0.5, 0.75, 1];

    gridLevels.forEach(function (level) {
      const y = yOf(level);
      parts.push('<line x1="' + margin.left + '" y1="' + y + '" x2="' + (width - margin.right) + '" y2="' + y + '" stroke="#e1dbd0" stroke-width="1"/>');
      parts.push('<text x="' + (margin.left - 9) + '" y="' + (y + 4) + '" text-anchor="end" font-size="11" fill="#676275">' + Math.round(level * 100) + '%</text>');
    });

    const thresholdY = yOf(0.75);
    parts.push('<line x1="' + margin.left + '" y1="' + thresholdY + '" x2="' + (width - margin.right) + '" y2="' + thresholdY + '" stroke="#c93630" stroke-width="1.5" stroke-dasharray="5 5" opacity=".8"/>');
    parts.push('<text x="' + (width - margin.right) + '" y="' + (thresholdY - 7) + '" text-anchor="end" font-size="10.5" font-weight="600" fill="#a52a24">порог 75%</text>');

    const tickStep = maxAttempts <= 10 ? 1 : Math.ceil(maxAttempts / 9);
    for (let k = 1; k <= maxAttempts; k += 1) {
      if (k !== 1 && k !== maxAttempts && k % tickStep !== 0) continue;
      const x = xOf(k);
      parts.push('<line x1="' + x + '" y1="' + (height - margin.bottom) + '" x2="' + x + '" y2="' + (height - margin.bottom + 5) + '" stroke="#b9b0a2" stroke-width="1"/>');
      parts.push('<text x="' + x + '" y="' + (height - margin.bottom + 21) + '" text-anchor="middle" font-size="11.5" fill="#676275">' + k + '</text>');
    }
    parts.push('<text x="' + (margin.left + innerWidth / 2) + '" y="' + (height - 9) + '" text-anchor="middle" font-size="11.5" font-weight="600" fill="#676275">Номер попытки</text>');
    parts.push('<text x="13" y="' + (margin.top + innerHeight / 2) + '" text-anchor="middle" font-size="11" fill="#676275" transform="rotate(-90 13 ' + (margin.top + innerHeight / 2) + ')">Доля верных, %</text>');

    // Individual blocks: thin lines and small points.
    stats.perBlock.forEach(function (item) {
      const history = item.history;
      if (!history.length) return;
      if (history.length > 1) {
        const d = history.map(function (entry, index) {
          return (index === 0 ? 'M' : 'L') + xOf(entry.attempt).toFixed(1) + ' ' + yOf(entry.pct).toFixed(1);
        }).join(' ');
        parts.push('<path d="' + d + '" fill="none" stroke="#bdb4a5" stroke-width="1.4" opacity=".82" stroke-linejoin="round" stroke-linecap="round"/>');
      }
      history.forEach(function (entry) {
        const label = '§ ' + item.entry.paragraph.num + ', абзац ' + item.entry.num + ' · попытка ' + entry.attempt + ': ' + entry.correct + ' из ' + entry.total + ' (' + K.fmtPct(entry.pct) + '%)';
        parts.push('<circle cx="' + xOf(entry.attempt).toFixed(1) + '" cy="' + yOf(entry.pct).toFixed(1) + '" r="3.7" fill="' + K.scoreColor(entry.pct) + '" stroke="#fcfaf5" stroke-width="1.5"><title>' + K.esc(label) + '</title></circle>');
      });
    });

    // Average line by attempt number.
    chartPoints = [];
    for (let k = 1; k <= maxAttempts; k += 1) {
      const average = attemptAverage(stats, k);
      if (average.avg === null) continue;
      chartPoints.push({
        k: k,
        avg: average.avg,
        n: average.count,
        x: xOf(k),
        y: yOf(average.avg)
      });
    }

    if (chartPoints.length > 1) {
      const avgPath = chartPoints.map(function (point, index) {
        return (index === 0 ? 'M' : 'L') + point.x.toFixed(1) + ' ' + point.y.toFixed(1);
      }).join(' ');
      parts.push('<path d="' + avgPath + '" fill="none" stroke="#1b1a27" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/>');
    }

    chartPoints.forEach(function (point) {
      const color = K.scoreColor(point.avg);
      const label = 'Попытка ' + point.k + ': средний балл ' + K.fmtPct(point.avg) + '%, ' + K.absWord(point.n) + ': ' + point.n + '.';
      parts.push('<g class="avg-point" tabindex="0" role="img" aria-label="' + K.esc(label) + '" data-k="' + point.k + '" transform="translate(' + point.x.toFixed(1) + ' ' + point.y.toFixed(1) + ')">' +
        '<circle class="avg-halo" r="14" fill="' + color + '" opacity=".16"/>' +
        '<circle class="avg-hit" r="18"/>' +
        '<circle class="avg-dot" r="6.6" fill="' + color + '" stroke="#fcfaf5" stroke-width="2.4"/>' +
      '</g>');
    });

    chart.innerHTML = '<svg viewBox="0 0 ' + width + ' ' + height + '" role="img" aria-label="График: доля верных ответов по номеру попытки. Точки средней линии можно посмотреть с клавиатуры.">' + parts.join('') + '</svg>';
    if (tooltip) {
      tooltip.hidden = true;
      tooltip.classList.remove('is-below');
    }

    function showTooltip(point) {
      if (!tooltip) return;
      tooltip.innerHTML = '<strong>Попытка ' + point.k + '</strong>' +
        '<span class="tt-main">Средний балл: ' + K.fmtPct(point.avg) + '%</span>' +
        '<span>Абзацев в попытке: ' + point.n + ' из ' + K.blocks.length + '</span>';
      tooltip.style.left = Math.max(96, Math.min(width - 96, point.x)) + 'px';
      tooltip.style.top = point.y + 'px';
      tooltip.classList.toggle('is-below', point.y < 92);
      tooltip.hidden = false;
    }

    chart.querySelectorAll('.avg-point').forEach(function (node) {
      const k = Number(node.getAttribute('data-k'));
      const point = chartPoints.find(function (item) { return item.k === k; });
      if (!point) return;
      node.addEventListener('pointerenter', function () { showTooltip(point); });
      node.addEventListener('pointerleave', hideTooltip);
      node.addEventListener('focus', function () { showTooltip(point); });
      node.addEventListener('blur', hideTooltip);
      node.addEventListener('click', function () { showTooltip(point); });
    });
  }

  K.cleanupChart = function () {
    if (chartObserver) {
      chartObserver.disconnect();
      chartObserver = null;
    }
    if (chartResizeHandler) {
      window.removeEventListener('resize', chartResizeHandler);
      chartResizeHandler = null;
    }
    if (chartResizeTimer) {
      window.clearTimeout(chartResizeTimer);
      chartResizeTimer = null;
    }
  };

  K.afterFinishRender = function () {
    const wrap = document.getElementById('chart-wrap');
    if (!wrap) return;
    drawChart();

    if ('ResizeObserver' in window) {
      let lastWidth = wrap.clientWidth;
      chartObserver = new ResizeObserver(function () {
        const nextWidth = wrap.clientWidth;
        if (Math.abs(nextWidth - lastWidth) < 4) return;
        lastWidth = nextWidth;
        window.clearTimeout(chartResizeTimer);
        chartResizeTimer = window.setTimeout(drawChart, 70);
      });
      chartObserver.observe(wrap);
    } else {
      let lastWidth = wrap.clientWidth;
      chartResizeHandler = function () {
        const nextWidth = wrap.clientWidth;
        if (Math.abs(nextWidth - lastWidth) < 4) return;
        lastWidth = nextWidth;
        window.clearTimeout(chartResizeTimer);
        chartResizeTimer = window.setTimeout(drawChart, 70);
      };
      window.addEventListener('resize', chartResizeHandler);
    }
  };

  /* ---------- Report export ---------- */
  K.downloadReport = function () {
    const stats = K.computeStats();
    const date = new Date().toISOString().slice(0, 10);
    const filename = 'spektr-otchet-' + date + '.json';
    const payload = {
      app: 'Спектр',
      chapter: DATA.title,
      chapterLabel: DATA.chapterLabel,
      completedAt: K.state.finishedAt || new Date().toISOString(),
      exportedAt: new Date().toISOString(),
      threshold: { correct: K.CFG.passCorrect, total: K.CFG.perBlock, percent: Math.round(K.CFG.threshold * 100) },
      summary: {
        averageLastPercent: K.fmtPct(stats.avgLast),
        blocksAtThreshold: stats.atThreshold,
        blocksTotal: K.blocks.length,
        growthPercentagePoints: Math.round(stats.growth * 100),
        totalAttempts: stats.totalAttempts,
        extraAttempts: stats.extraAttempts,
        pearsonR: stats.r === null ? null : Number(stats.r.toFixed(4))
      },
      attempts: stats.attempts.map(function (item) {
        return {
          paragraph: item.paragraphNum,
          block: item.blockNum,
          stage: item.stage,
          attempt: item.attempt,
          correct: item.correct,
          total: item.total,
          percent: K.fmtPct(item.pct)
        };
      })
    };

    try {
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(function () { URL.revokeObjectURL(url); }, 1200);
      K.toast('Отчёт сохранён: ' + filename);
    } catch (error) {
      K.toast('Не удалось сохранить файл в этом окне');
    }
  };
})();
