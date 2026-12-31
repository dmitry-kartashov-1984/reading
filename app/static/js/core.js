(function () {
  'use strict';

  const App = window.App = {
    me: null,
    view: 'loading',
    params: {},
    views: {},
    after: {},
    state: {},
    modalConfirm: null,
    modalSubmit: null,
    modalForm: null,
    timerId: null
  };

  const STOPS = [
    [0, [201, 54, 48]], [0.25, [224, 88, 63]], [0.5, [214, 94, 119]],
    [0.75, [154, 88, 214]], [1, [91, 53, 199]]
  ];

  App.esc = (value) => String(value == null ? '' : value)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  App.arrow = '<span class="arrow" aria-hidden="true">→</span>';
  App.plural = (n, one, few, many) => {
    const a = Math.abs(n) % 100; const b = a % 10;
    if (a > 10 && a < 20) return many;
    if (b === 1) return one;
    if (b >= 2 && b <= 4) return few;
    return many;
  };
  App.absWord = (n) => App.plural(n, 'абзац', 'абзаца', 'абзацев');
  App.attemptWord = (n) => App.plural(n, 'попытка', 'попытки', 'попыток');
  App.pct = (pct) => Math.round((Number(pct) || 0) * 100);
  App.fmtR = (r) => (r === null || r === undefined) ? 'r = —' : 'r = ' + (r < 0 ? '−' : '+') + Math.abs(r).toFixed(2).replace('.', ',');
  App.fmtSigned = (v) => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(Math.round(v));
  App.fmtDate = (iso) => {
    if (!iso) return '—';
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? '—' : d.toLocaleString('ru-RU', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  };
  App.fmtTime = (seconds) => {
    const s = Math.max(0, Math.floor(seconds));
    return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
  };
  App.scoreRGB = (value) => {
    const pct = Math.max(0, Math.min(1, Number(value) || 0));
    for (let i = 0; i < STOPS.length - 1; i += 1) {
      const [a, ca] = STOPS[i]; const [b, cb] = STOPS[i + 1];
      if (pct <= b) { const t = (pct - a) / (b - a); return ca.map((x, j) => Math.round(x + (cb[j] - x) * t)); }
    }
    return STOPS[STOPS.length - 1][1];
  };
  App.scoreColor = (value) => { const c = App.scoreRGB(value); return `rgb(${c[0]}, ${c[1]}, ${c[2]})`; };
  App.tintColor = (value, strength) => {
    const c = App.scoreRGB(value); const a = strength == null ? 0.24 : strength; const base = [252, 250, 245];
    return `rgb(${base.map((b, i) => Math.round(b + (c[i] - b) * a)).join(', ')})`;
  };
  App.bars = (count, total) => Array.from({ length: total }, (_, i) => `<i${i < count ? ' class="is-on"' : ''}></i>`).join('');

  App.toast = (message) => {
    const node = document.getElementById('toast'); if (!node) return;
    node.textContent = message; node.classList.add('is-visible');
    clearTimeout(App._toastTimer); App._toastTimer = setTimeout(() => node.classList.remove('is-visible'), 3200);
  };

  App.errorText = (error) => {
    if (!error) return 'Неизвестная ошибка';
    if (error.status === 0) return 'Сервер недоступен. Проверьте подключение и попробуйте ещё раз.';
    return error.message || 'Не удалось выполнить действие';
  };

  App.request = async (method, url, body, options) => {
    const opts = options || {};
    const init = { method, credentials: 'same-origin', headers: {} };
    if (body !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(body); }
    let response;
    try { response = await fetch('/api' + url, init); }
    catch (e) { const err = new Error('Сервер недоступен'); err.status = 0; throw err; }
    const text = await response.text(); let data = null;
    if (text) { try { data = JSON.parse(text); } catch (e) { data = text; } }
    if (!response.ok) {
      let detail = data && data.detail;
      if (Array.isArray(detail)) detail = detail.map((item) => item.message || JSON.stringify(item)).join('; ');
      if (detail && typeof detail === 'object') detail = detail.message || JSON.stringify(detail);
      const error = new Error(detail || `Ошибка запроса (${response.status})`); error.status = response.status; error.data = data;
      if (response.status === 401 && !opts.skipAuthRedirect) { App.me = null; App.navigate('auth'); }
      throw error;
    }
    return data;
  };
  App.get = (url, options) => App.request('GET', url, undefined, options);
  App.post = (url, body, options) => App.request('POST', url, body === undefined ? {} : body, options);
  App.put = (url, body) => App.request('PUT', url, body);
  App.patch = (url, body) => App.request('PATCH', url, body);
  App.del = (url) => App.request('DELETE', url);

  App.stopTimer = () => { if (App.timerId) { clearInterval(App.timerId); App.timerId = null; } };

  App.openModal = (html, wide) => {
    const root = document.getElementById('modal-root');
    root.innerHTML = `<div class="modal-backdrop" data-action="backdrop-close"><div class="modal${wide ? ' modal-wide' : ''}" role="dialog" aria-modal="true">${html}</div></div>`;
    document.body.classList.add('modal-open');
    const focusable = root.querySelector('[data-autofocus], input, select, textarea, button');
    if (focusable) focusable.focus();
  };
  App.closeModal = () => {
    const root = document.getElementById('modal-root'); if (root) root.innerHTML = '';
    document.body.classList.remove('modal-open'); App.modalConfirm = null; App.modalSubmit = null; App.modalForm = null;
  };
  App.modalError = (message) => {
    const node = document.getElementById('modal-error'); if (node) { node.hidden = !message; node.textContent = message || ''; }
  };
  App.confirm = (options) => {
    App.modalConfirm = { action: options.action, payload: options.payload || null };
    App.openModal(
      '<button class="modal-close" type="button" data-action="close-modal" aria-label="Закрыть окно">×</button>' +
      '<p class="eyebrow">Подтверждение</p><h2>' + App.esc(options.title) + '</h2>' +
      '<p class="modal-body">' + App.esc(options.body) + '</p>' +
      '<div class="modal-actions"><button class="btn btn-secondary" type="button" data-action="close-modal" data-autofocus>' + App.esc(options.cancelLabel || 'Остаться') + '</button>' +
      '<button class="btn ' + (options.danger === false ? 'btn-primary' : 'btn-danger') + '" type="button" data-action="modal-confirm">' + App.esc(options.confirmLabel || 'Подтвердить') + '</button></div>'
    );
  };

  App.renderHeader = () => {
    const steps = document.getElementById('topsteps'); const user = document.getElementById('user-area');
    const flowViews = ['read', 'quiz', 'reread', 'attemptResult', 'finalIntro', 'finalQuiz', 'finish'];
    if (App.me && flowViews.includes(App.view)) {
      const active = App.view === 'finish' ? 2 : ['finalIntro', 'finalQuiz'].includes(App.view) ? 1 : 0;
      const data = [['01', 'Глава'], ['02', 'Выходной тест'], ['03', 'Результат']];
      steps.hidden = false;
      steps.innerHTML = '<ol>' + data.map((item, i) => `<li class="topstep ${i === active ? 'is-active' : i < active ? 'is-done' : ''}"${i === active ? ' aria-current="step"' : ''}><span class="topstep-n" aria-hidden="true">${item[0]}</span><span>${item[1]}</span></li>`).join('<li class="topstep-sep" aria-hidden="true"></li>') + '</ol>';
    } else { steps.hidden = true; steps.innerHTML = ''; }

    if (!App.me) { user.innerHTML = ''; return; }
    const inAdmin = App.view.indexOf('admin') === 0;
    const adminBtn = App.me.role === 'admin'
      ? `<button class="top-link-btn${inAdmin ? ' is-active' : ''}" type="button" data-action="${inAdmin ? 'go-dashboard' : 'open-admin'}">${inAdmin ? 'К обучению' : 'Админ-панель'}</button>` : '';
    user.innerHTML = `<div class="user-chip"><strong>${App.esc(App.me.login)}</strong><small>${App.me.role === 'admin' ? 'администратор' : 'студент'}</small></div>${adminBtn}<button class="top-link-btn" type="button" data-action="logout">Выйти</button>`;
  };

  App.navigate = (view, params) => {
    App.stopTimer();
    App.view = view; App.params = params || {};
    App.render();
    window.scrollTo(0, 0);
    const main = document.getElementById('app');
    if (main) main.focus({ preventScroll: true });
  };

  App.render = (skipAfter) => {
    App.renderHeader();
    const main = document.getElementById('app');
    const view = App.views[App.view] || App.views.auth;
    main.innerHTML = view(App.params);
    if (!skipAfter && App.after[App.view]) App.after[App.view](App.params);
  };
})();
