(function () {
  'use strict';

  const K = window.SpektrApp = {};
  const DATA = window.SPEKTR;

  const CFG = K.CFG = {
    version: 1,
    storageKey: 'spektr-reading-chapter-v1',
    passCorrect: 3,
    perBlock: 4,
    threshold: 0.75
  };

  const COLOR_STOPS = [
    [0.00, [201, 54, 48]],
    [0.25, [224, 88, 63]],
    [0.50, [214, 94, 119]],
    [0.75, [154, 88, 214]],
    [1.00, [91, 53, 199]]
  ];

  K.paragraphs = DATA.paragraphs;
  K.blocks = [];
  K.byId = {};

  K.paragraphs.forEach(function (paragraph, pIndex) {
    paragraph.blocks.forEach(function (block, bIndex) {
      const kicker = DATA.KICKERS[bIndex];
      block._pIndex = pIndex;
      block._bIndex = bIndex;
      block._num = bIndex + 1;
      block._kicker = kicker;
      block.questions.forEach(function (question, qIndex) {
        question.id = block.id + 'q' + (qIndex + 1);
        question._blockId = block.id;
        question._num = qIndex + 1;
        question._level = DATA.Q_LEVELS[qIndex];
      });
      const entry = {
        block: block,
        paragraph: paragraph,
        pIndex: pIndex,
        bIndex: bIndex,
        num: bIndex + 1,
        kicker: kicker
      };
      K.blocks.push(entry);
      K.byId[block.id] = entry;
    });
  });

  K.allQuestionCount = function () {
    return K.blocks.length * CFG.perBlock;
  };

  K.freshState = function () {
    return {
      version: CFG.version,
      screen: 'start',
      stage: 'study',
      paragraphIndex: 0,
      queue: [],
      draft: {},
      history: {},
      lastResult: null,
      selectedAttempt: 1,
      startedAt: null,
      finishedAt: null
    };
  };

  K.state = K.freshState();

  /* ---------- Utilities ---------- */
  K.esc = function (value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  };

  K.plural = function (n, one, few, many) {
    const abs = Math.abs(n) % 100;
    const last = abs % 10;
    if (abs > 10 && abs < 20) return many;
    if (last === 1) return one;
    if (last >= 2 && last <= 4) return few;
    return many;
  };

  K.absWord = function (n) { return K.plural(n, 'абзац', 'абзаца', 'абзацев'); };
  K.attemptWord = function (n) { return K.plural(n, 'попытка', 'попытки', 'попыток'); };

  K.capitalize = function (text) {
    return text ? text.charAt(0).toUpperCase() + text.slice(1) : text;
  };

  K.listAbs = function (nums) {
    const list = Array.from(new Set(nums)).sort(function (a, b) { return a - b; });
    if (list.length === 1) return 'абзац ' + list[0];
    if (list.length === 2) return 'абзацы ' + list[0] + ' и ' + list[1];
    if (list.length === 3 && list[0] === 1 && list[1] === 2 && list[2] === 3) return 'абзацы 1–3';
    return 'абзацы ' + list.slice(0, -1).join(', ') + ' и ' + list[list.length - 1];
  };

  K.fmtPct = function (pct) { return Math.round(pct * 100); };
  K.fmtSigned = function (value, digits) {
    const sign = value > 0.0005 ? '+' : value < -0.0005 ? '−' : '';
    return sign + Math.abs(value).toFixed(digits == null ? 0 : digits).replace('.', ',');
  };
  K.fmtR = function (r) {
    if (r === null) return 'r = —';
    return 'r = ' + (r < 0 ? '−' : '+') + Math.abs(r).toFixed(2).replace('.', ',');
  };

  K.reducedMotion = function () {
    return window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  };

  K.arrow = '<span class="arrow" aria-hidden="true">→</span>';

  /* ---------- Deterministic option order ---------- */
  function hashString(text) {
    let hash = 2166136261;
    for (let i = 0; i < text.length; i += 1) {
      hash ^= text.charCodeAt(i);
      hash = Math.imul(hash, 16777619);
    }
    return hash >>> 0;
  }

  function mulberry32(seed) {
    let value = seed >>> 0;
    return function () {
      value = (value + 0x6D2B79F5) | 0;
      let t = Math.imul(value ^ (value >>> 15), 1 | value);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  K.optionOrder = function (question, attemptNo) {
    const order = question.options.map(function (_, index) { return index; });
    const rng = mulberry32(hashString(question.id + '|' + attemptNo));
    for (let i = order.length - 1; i > 0; i -= 1) {
      const j = Math.floor(rng() * (i + 1));
      const tmp = order[i];
      order[i] = order[j];
      order[j] = tmp;
    }
    return order;
  };

  /* ---------- Attempts ---------- */
  K.historyOf = function (blockId) {
    return K.state.history[blockId] || [];
  };

  K.nextAttemptNo = function (blockId) {
    return K.historyOf(blockId).length + 1;
  };

  K.attemptOf = function (blockId, attemptNo) {
    return K.historyOf(blockId).find(function (item) { return item.attempt === attemptNo; }) || null;
  };

  K.lastAttempt = function (blockId) {
    const history = K.historyOf(blockId);
    return history.length ? history[history.length - 1] : null;
  };

  K.recordAttempt = function (blockId, correct, total, stage) {
    const history = K.state.history[blockId] || (K.state.history[blockId] = []);
    const record = {
      stage: stage,
      correct: correct,
      total: total,
      pct: correct / total,
      attempt: history.length + 1,
      ts: Date.now()
    };
    history.push(record);
    return record;
  };

  /* ---------- Colour scale: 0% red -> 100% violet ---------- */
  function blend(a, b, t) {
    return Math.round(a + (b - a) * t);
  }

  K.scoreRGB = function (pct) {
    const value = Math.max(0, Math.min(1, Number(pct) || 0));
    for (let i = 0; i < COLOR_STOPS.length - 1; i += 1) {
      const left = COLOR_STOPS[i];
      const right = COLOR_STOPS[i + 1];
      if (value <= right[0]) {
        const t = (value - left[0]) / (right[0] - left[0]);
        return [
          blend(left[1][0], right[1][0], t),
          blend(left[1][1], right[1][1], t),
          blend(left[1][2], right[1][2], t)
        ];
      }
    }
    return COLOR_STOPS[COLOR_STOPS.length - 1][1].slice();
  };

  K.scoreColor = function (pct) {
    const rgb = K.scoreRGB(pct);
    return 'rgb(' + rgb[0] + ', ' + rgb[1] + ', ' + rgb[2] + ')';
  };

  K.tintColor = function (pct, strength) {
    const rgb = K.scoreRGB(pct);
    const amount = strength == null ? 0.24 : strength;
    const base = [252, 250, 245];
    return 'rgb(' +
      blend(base[0], rgb[0], amount) + ', ' +
      blend(base[1], rgb[1], amount) + ', ' +
      blend(base[2], rgb[2], amount) + ')';
  };

  /* ---------- Statistics ---------- */
  K.pearson = function (xs, ys) {
    const n = xs.length;
    if (n < 2 || ys.length !== n) return null;
    let meanX = 0;
    let meanY = 0;
    for (let i = 0; i < n; i += 1) { meanX += xs[i]; meanY += ys[i]; }
    meanX /= n;
    meanY /= n;
    let numerator = 0;
    let varX = 0;
    let varY = 0;
    for (let i = 0; i < n; i += 1) {
      const dx = xs[i] - meanX;
      const dy = ys[i] - meanY;
      numerator += dx * dy;
      varX += dx * dx;
      varY += dy * dy;
    }
    if (varX === 0 || varY === 0) return null;
    return Math.max(-1, Math.min(1, numerator / Math.sqrt(varX * varY)));
  };

  K.corrInterpretation = function (r) {
    if (r === null) return 'Недостаточно разброса данных, чтобы оценить связь.';
    const abs = Math.abs(r);
    if (abs < 0.2) return 'Связь почти не выражена: результат слабо зависит от номера попытки.';
    const strength = abs < 0.4 ? 'Слабая' : abs < 0.6 ? 'Умеренная' : abs < 0.8 ? 'Заметная' : 'Сильная';
    const direction = r > 0 ? 'положительная' : 'отрицательная';
    const tail = r > 0
      ? 'чем больше номер попытки, тем выше результат.'
      : 'чем больше номер попытки, тем ниже результат.';
    return strength + ' ' + direction + ' связь: ' + tail + ' Это описание ваших данных, а не доказательство причины.';
  };

  K.wordForAttempts = function (r) {
    return K.attemptWord(Math.round(r));
  };

  K.computeStats = function () {
    const state = K.state;
    const perBlock = [];
    const attempts = [];

    K.blocks.forEach(function (entry) {
      const block = entry.block;
      const history = K.historyOf(block.id);
      history.forEach(function (item) {
        attempts.push({
          blockId: block.id,
          paragraphNum: entry.paragraph.num,
          blockNum: entry.num,
          attempt: item.attempt,
          stage: item.stage,
          correct: item.correct,
          total: item.total,
          pct: item.pct,
          ts: item.ts
        });
      });
      perBlock.push({
        entry: entry,
        history: history,
        first: history.length ? history[0] : null,
        last: history.length ? history[history.length - 1] : null
      });
    });

    const withFirst = perBlock.filter(function (item) { return item.first; });
    const withLast = perBlock.filter(function (item) { return item.last; });
    const avgFirst = withFirst.length ? withFirst.reduce(function (sum, item) { return sum + item.first.pct; }, 0) / withFirst.length : 0;
    const avgLast = withLast.length ? withLast.reduce(function (sum, item) { return sum + item.last.pct; }, 0) / withLast.length : 0;
    const atThreshold = withLast.filter(function (item) { return item.last.correct >= CFG.passCorrect; }).length;
    const totalAttempts = attempts.length;
    const extraAttempts = Math.max(0, totalAttempts - K.blocks.length * 2);
    const maxAttempts = Math.max(1, perBlock.reduce(function (max, item) { return Math.max(max, item.history.length); }, 1));
    const r = K.pearson(attempts.map(function (item) { return item.attempt; }), attempts.map(function (item) { return item.pct; }));

    return {
      perBlock: perBlock,
      attempts: attempts,
      totalAttempts: totalAttempts,
      extraAttempts: extraAttempts,
      avgFirst: avgFirst,
      avgLast: avgLast,
      growth: avgLast - avgFirst,
      atThreshold: atThreshold,
      maxAttempts: maxAttempts,
      r: r
    };
  };

  /* ---------- Persistence ---------- */
  K.saveState = function () {
    try {
      window.localStorage.setItem(CFG.storageKey, JSON.stringify(K.state));
    } catch (error) { /* storage may be unavailable in a sandboxed preview */ }
  };

  K.loadState = function () {
    try {
      const raw = window.localStorage.getItem(CFG.storageKey);
      if (!raw) return false;
      const parsed = JSON.parse(raw);
      const screens = ['start', 'read', 'quiz', 'attemptResult', 'reread', 'finalIntro', 'finish'];
      if (!parsed || parsed.version !== CFG.version || screens.indexOf(parsed.screen) === -1) return false;
      const merged = Object.assign(K.freshState(), parsed);
      if (!merged.history || typeof merged.history !== 'object') merged.history = {};
      if (!merged.draft || typeof merged.draft !== 'object') merged.draft = {};
      if (!Array.isArray(merged.queue)) merged.queue = [];
      merged.queue = merged.queue.filter(function (id) { return !!K.byId[id]; });
      merged.paragraphIndex = Math.max(0, Math.min(K.paragraphs.length - 1, Number(merged.paragraphIndex) || 0));
      merged.selectedAttempt = Math.max(1, Number(merged.selectedAttempt) || 1);
      if (['read', 'reread', 'quiz', 'attemptResult'].indexOf(merged.screen) !== -1 && merged.queue.length === 0 && merged.screen !== 'read') {
        // a saved quiz without a queue cannot be resumed meaningfully
        if (merged.screen !== 'attemptResult') return false;
      }
      K.state = merged;
      return true;
    } catch (error) {
      return false;
    }
  };

  K.clearSavedState = function () {
    try { window.localStorage.removeItem(CFG.storageKey); } catch (error) { /* ignore */ }
  };

  /* ---------- Toast ---------- */
  let toastTimer = null;
  K.toast = function (message) {
    const node = document.getElementById('toast');
    if (!node) return;
    node.textContent = message;
    node.classList.add('is-visible');
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(function () { node.classList.remove('is-visible'); }, 2800);
  };

  /* ---------- Header and screen switching ---------- */
  K.renderHeader = function () {
    const state = K.state;
    const activeIndex = state.screen === 'start' ? -1 : state.screen === 'finish' ? 2 : state.stage === 'final' ? 1 : 0;
    const stepsNode = document.getElementById('topsteps');
    const resetNode = document.getElementById('reset-top');

    resetNode.hidden = false;
    resetNode.textContent = state.screen === 'finish' ? 'Пройти заново' : 'Начать заново';

    if (activeIndex < 0) {
      stepsNode.hidden = true;
      stepsNode.innerHTML = '';
      return;
    }

    const steps = [
      { n: '01', label: 'Глава' },
      { n: '02', label: 'Контрольный круг' },
      { n: '03', label: 'Результат' }
    ];
    const parts = [];
    steps.forEach(function (step, index) {
      const cls = index === activeIndex ? 'is-active' : index < activeIndex ? 'is-done' : '';
      parts.push('<li class="topstep ' + cls + '"' + (index === activeIndex ? ' aria-current="step"' : '') + '>' +
        '<span class="topstep-n" aria-hidden="true">' + step.n + '</span><span>' + step.label + '</span></li>');
      if (index < steps.length - 1) parts.push('<li class="topstep-sep" aria-hidden="true"></li>');
    });
    stepsNode.innerHTML = '<ol>' + parts.join('') + '</ol>';
    stepsNode.hidden = false;
  };

  K.renderApp = function (focusMain) {
    if (K.cleanupChart) K.cleanupChart();

    const state = K.state;
    const main = document.getElementById('app');
    const view = K.views[state.screen] || K.views.start;
    K.renderHeader();
    main.innerHTML = view();
    if (state.screen === 'finish' && K.afterFinishRender) K.afterFinishRender();
    if (state.screen === 'quiz' && K.updateQuizProgress) K.updateQuizProgress();
    K.saveState();

    if (focusMain) {
      main.focus({ preventScroll: true });
      window.scrollTo(0, 0);
    }
  };

  K.views = {};
})();
