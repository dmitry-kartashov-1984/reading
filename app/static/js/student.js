(function () {
  'use strict';
  const App = window.App;
  const S = App.student = {};
  const state = App.state;

  function listAbs(nums) {
    const list = Array.from(new Set(nums)).sort((a, b) => a - b);
    if (list.length === 1) return 'абзац ' + list[0];
    if (list.length === 2) return 'абзацы ' + list[0] + ' и ' + list[1];
    if (list.length === 3) return 'абзацы 1–3';
    return 'абзацы ' + list.slice(0, -1).join(', ') + ' и ' + list[list.length - 1];
  }
  App.listAbs = listAbs;

  function currentParagraph() {
    const rs = state.runState;
    return rs ? rs.paragraphs.find((p) => p.id === rs.run.current_paragraph_id) || null : null;
  }
  function blockByNum(paragraph, num) {
    return paragraph ? paragraph.blocks.find((b) => b.num === num) : null;
  }
  function allQuestions() {
    if (state.attempt.stage === 'final') return state.attempt.questions;
    return state.attempt.blocks.flatMap((b) => b.questions);
  }

  /* ---------- Authentication ---------- */
  App.views.auth = function (params) {
    const mode = params && params.mode ? params.mode : 'login';
    const isLogin = mode === 'login';
    return '<section class="view auth-wrap">' +
      '<div class="auth-copy">' +
        '<p class="eyebrow">Глава 01 · Физика света</p>' +
        '<h1>Почему небо <span class="c-blue">синее</span>,<br>а закат <span class="c-red">красный</span></h1>' +
        '<p class="lead">Учебная платформа «Спектр»: читайте параграфы, отвечайте на вопросы по абзацам, проходите выходной тест с таймером и смотрите, как меняется результат от попытки к попытке.</p>' +
        '<div class="auth-facts">' +
          '<div class="auth-fact"><strong>2</strong><span>параграфа</span></div>' +
          '<div class="auth-fact"><strong>6</strong><span>абзацев</span></div>' +
          '<div class="auth-fact"><strong>12</strong><span>вопросов в выходном тесте</span></div>' +
          '<div class="auth-fact"><strong>15 мин</strong><span>на выходной тест</span></div>' +
        '</div>' +
      '</div>' +
      '<div class="auth-card">' +
        '<div class="auth-tabs" role="tablist">' +
          `<button class="auth-tab${isLogin ? ' is-active' : ''}" type="button" role="tab" aria-selected="${isLogin}" data-action="auth-mode" data-mode="login">Вход</button>` +
          `<button class="auth-tab${!isLogin ? ' is-active' : ''}" type="button" role="tab" aria-selected="${!isLogin}" data-action="auth-mode" data-mode="register">Регистрация</button>` +
        '</div>' +
        `<h2>${isLogin ? 'Вход в личный кабинет' : 'Новый пользователь'}</h2>` +
        `<p>${isLogin ? 'Введите номер группы, номер в списке и пароль. Логин формируется автоматически: например, ИУ7-21Б-12.' : 'Логин создаётся из номера группы и номера в списке. Пароль должен содержать не менее 8 символов.'}</p>` +
        `<form id="${isLogin ? 'login-form' : 'register-form'}" novalidate>` +
          '<div class="form-grid">' +
            '<div class="field"><label for="auth-group">Номер группы</label><input id="auth-group" name="group_number" required maxlength="20" placeholder="ИУ7-21Б" autocomplete="username"></div>' +
            '<div class="field"><label for="auth-number">Номер в списке</label><input id="auth-number" name="list_number" type="number" min="1" max="200" required placeholder="12" autocomplete="username"></div>' +
            `<div class="field is-wide"><label for="auth-password">Пароль</label><input id="auth-password" name="password" type="password" required minlength="${isLogin ? 1 : 8}" placeholder="${isLogin ? 'Ваш пароль' : 'Не менее 8 символов'}" autocomplete="${isLogin ? 'current-password' : 'new-password'}"></div>` +
          '</div>' +
          `<p id="auth-message" class="form-message" hidden></p>` +
          `<div class="form-actions"><button class="btn btn-primary btn-lg" type="submit">${isLogin ? 'Войти' : 'Создать пользователя'} ${App.arrow}</button></div>` +
        '</form>' +
      '</div>' +
    '</section>';
  };

  App.after.auth = function () {
    const group = document.getElementById('auth-group'); if (group) group.focus({ preventScroll: true });
  };

  /* ---------- Dashboard ---------- */
  App.views.dashboard = function () {
    const me = App.me;
    const data = state.dashboard;
    const head = '<header class="dash-hero"><div><p class="eyebrow">Личный кабинет</p><h1>Здравствуйте, ' + App.esc(me.login) + '</h1><p class="lead">Ваш логин — номер группы и номер в списке. Ниже — глава, активная попытка и история результатов.</p></div></header>';
    if (!data) return '<section class="view">' + head + '<div class="empty-note">Загружаем главы и результаты…</div></section>';

    const activeByChapter = {};
    (data.runs || []).forEach((r) => { activeByChapter[r.chapter_id] = r; });
    const chapters = data.chapters.length ? data.chapters.map((chapter) => {
      const active = activeByChapter[chapter.id];
      const minutes = Math.round((chapter.final_time_seconds || 900) / 60);
      const primary = active
        ? `<button class="btn btn-primary btn-lg" type="button" data-action="resume-run" data-run="${active.id}">Продолжить главу ${App.arrow}</button>`
        : `<button class="btn btn-primary btn-lg" type="button" data-action="start-chapter" data-chapter="${chapter.id}">Начать главу ${App.arrow}</button>`;
      return '<article class="chapter-card">' +
        '<p class="eyebrow">Глава 01 · ' + minutes + ' минут на выходной тест</p>' +
        '<h2>' + App.esc(chapter.title) + '</h2><p>' + App.esc(chapter.description) + '</p>' +
        '<div class="chapter-stats">' +
          `<div class="chapter-stat"><strong>${chapter.stats.paragraphs}</strong><span>параграфа</span></div>` +
          `<div class="chapter-stat"><strong>${chapter.stats.blocks}</strong><span>абзацев</span></div>` +
          `<div class="chapter-stat"><strong>${chapter.stats.stage_questions}</strong><span>вопросов в этапах</span></div>` +
          `<div class="chapter-stat"><strong>${chapter.stats.final_questions}</strong><span>в выходном тесте</span></div>` +
        '</div>' +
        `<div class="form-actions">${primary}${active ? '<span class="field-hint">Попытка уже начата — можно продолжить с того же места.</span>' : '<span class="field-hint">Порог этапа — 3 из 4. Правильные ответы не показываются.</span>'}</div>` +
      '</article>';
    }).join('') : '<div class="empty-note">Опубликованных глав пока нет. Администратор может добавить главу в панели управления.</div>';

    const activeRuns = (data.runs || []).length ? data.runs.map((run) => {
      const stageText = run.stage === 'final_in_progress' ? 'Выходной тест' : run.stage === 'final_ready' ? 'Готов выходной тест' : 'Изучение параграфов';
      return `<li class="side-item"><div><strong>${App.esc(run.chapter_title || 'Глава')}</strong><small>${stageText} · начата ${App.fmtDate(run.started_at)}</small></div><button class="btn btn-secondary btn-sm" type="button" data-action="resume-run" data-run="${run.id}">Продолжить</button></li>`;
    }).join('') : '<li class="side-item"><span>Активных попыток нет.</span></li>';

    const side = '<aside class="side-card"><h3>Активная попытка</h3><ul class="side-list">' + activeRuns + '</ul>' +
      '<h3 style="margin-top:18px">Как устроено занятие</h3><ol class="side-list" style="padding-left:18px;color:var(--muted);font-size:12.5px;line-height:1.55">' +
      '<li>Читаете параграф: три абзаца от простого к сложному.</li><li>Отвечаете по 4 вопроса на абзац; порог — 3 верных из 4.</li><li>Проваленный абзац открывается снова; можно сдаться и идти дальше.</li><li>В конце — выходной тест из 12 вопросов на 15 минут.</li></ol></aside>';

    const results = data.results.length ? data.results.map((row) => '<tr>' +
      `<td>${App.fmtDate(row.completed_at)}</td><td>${App.esc(row.chapter_title || '—')}</td>` +
      `<td class="num"><span class="badge ${row.final_passed ? 'badge-ok' : 'badge-bad'}">${row.final_correct} / ${row.final_total} · ${row.final_percent}%</span>${row.timed_out ? ' <span class="badge">время истекло</span>' : ''}</td>` +
      `<td class="num">${row.total_attempts}</td><td class="num">${row.pearson_r_display}</td>` +
      `<td><button class="btn btn-secondary btn-sm" type="button" data-action="open-report" data-run="${row.id}">Открыть отчёт</button></td></tr>`).join('') : '';

    const history = '<section class="section-block"><div class="section-block-head"><h2>История результатов</h2></div>' +
      (data.results.length
        ? '<div class="table-scroll"><table class="data-table"><thead><tr><th>Завершено</th><th>Глава</th><th>Выходной тест</th><th>Попыток</th><th>Корреляция</th><th></th></tr></thead><tbody>' + results + '</tbody></table></div>'
        : '<div class="empty-note">Завершённых попыток пока нет. Начните главу — после выходного теста здесь появится отчёт с картой и графиком.</div>') +
      '</section>';

    return '<section class="view">' + head + '<div class="chapter-grid"><div>' + chapters + '</div>' + side + '</div>' + history + '</section>';
  };

  App.after.dashboard = async function () {
    if (state.dashboard) return;
    try {
      const [chapters, runs, results] = await Promise.all([
        App.get('/chapters?limit=20'), App.get('/runs?status=in_progress&limit=10'), App.get('/results?limit=10')
      ]);
      state.dashboard = { chapters: chapters.items, runs: runs.items, results: results.items, totalResults: results.total };
      App.render(true);
    } catch (error) { App.toast(App.errorText(error)); }
  };

  S.goDashboard = () => { state.dashboard = null; state.runState = null; state.report = null; App.navigate('dashboard'); };

  S.startChapter = async (chapterId) => {
    try {
      const runState = await App.post(`/chapters/${chapterId}/runs`);
      state.runId = runState.run.id; state.runState = runState; state.result = null; state.report = null;
      S.routeRun();
    } catch (error) { App.toast(App.errorText(error)); }
  };

  S.openRun = async (runId) => {
    try {
      const runState = await App.get(`/runs/${runId}`);
      state.runId = runState.run.id; state.runState = runState; state.result = null; state.report = null;
      S.routeRun();
    } catch (error) { App.toast(App.errorText(error)); }
  };

  S.routeRun = async () => {
    const rs = state.runState;
    if (!rs) { S.goDashboard(); return; }
    if (rs.run.status === 'completed') { App.navigate('finish', { runId: rs.run.id }); return; }
    if (rs.run.stage === 'final_ready') { App.navigate('finalIntro'); return; }
    if (rs.run.stage === 'final_in_progress' && rs.final_attempt) {
      try {
        const attempt = await App.get(`/attempts/${rs.final_attempt.attempt_id}`);
        if (attempt.status === 'submitted') { S.completeFinal(attempt); return; }
        S.setFinalAttempt(attempt); App.navigate('finalQuiz');
      } catch (error) { App.toast(App.errorText(error)); S.goDashboard(); }
      return;
    }
    if (rs.last_attempt) { state.result = rs.last_attempt; App.navigate('attemptResult'); return; }
    App.navigate('read');
  };

  /* ---------- Reading ---------- */
  function readBlockHTML(block) {
    return '<section class="read-block"><div class="read-block-meta"><span class="read-num" aria-hidden="true">0' + block.num + '</span><div><span class="block-kicker">Абзац ' + block.num + ' · ' + App.esc(block.kicker) + '</span><span class="complexity-bars" aria-hidden="true">' + App.bars(block.complexity_bars, 5) + '</span></div></div><p>' + App.esc(block.text) + '</p></section>';
  }

  App.views.read = function () {
    const rs = state.runState; const p = currentParagraph(); if (!p) return '<section class="view"><div class="empty-note">Параграф не найден.</div></section>';
    const track = rs.paragraphs.map((item) => `<i class="${item.status === 'active' ? 'is-active' : item.status === 'done' ? 'is-done' : ''}"></i>`).join('');
    const ladder = p.blocks.map((b) => `<li class="ladder-item"><span class="ladder-rank">0${b.num}</span><div><span class="ladder-bars" aria-hidden="true">${App.bars(b.complexity_bars, 5)}</span><strong>${App.esc(b.kicker)}</strong><small>${App.esc(b.title)}</small></div></li>`).join('');
    const chips = `<div class="rail-meta"><span>${p.blocks.length} абзаца</span><span>${p.blocks.reduce((n, b) => n + (b.regular_questions || 0), 0)} вопросов</span><span>порог 3 из 4</span></div>`;
    return '<section class="view reader-view">' +
      `<div class="view-heading"><div><p class="eyebrow">Чтение главы · Параграф ${p.num} из ${rs.paragraphs.length}</p><h1>${App.esc(p.title)}</h1><p class="lead">${App.esc(p.lead)}</p></div><div class="para-track" role="img" aria-label="Параграф ${p.num} из ${rs.paragraphs.length}">${track}</div></div>` +
      '<div class="reader-layout"><aside class="reader-rail" aria-label="Структура параграфа"><div class="rail-card"><span class="rail-kicker">Сложность текста</span><ol class="ladder-vertical">' + ladder + '</ol><p class="rail-hint">От абзаца к абзацу текст становится сложнее. Внутри одного абзаца уровень всё время одинаковый.</p></div>' + chips + '</aside>' +
      '<article class="paper reading-paper"><div class="paper-topline"><span>Текст параграфа</span><span>' + p.num + ' / ' + rs.paragraphs.length + '</span></div>' + p.blocks.map(readBlockHTML).join('') +
      `<div class="paper-cta"><div class="paper-cta-copy"><strong>Текст прочитан?</strong><span>Дальше — вопросы по абзацам. Отвечать можно, не возвращаясь к тексту.</span></div><button class="btn btn-primary btn-lg" type="button" data-action="to-quiz">Перейти к вопросам ${App.arrow}</button></div></article></div></section>`;
  };

  App.views.reread = function () {
    const rs = state.runState; const p = currentParagraph(); const result = state.result;
    if (!p || !result) return '<section class="view"><div class="empty-note">Нет данных для повторного чтения.</div></section>';
    const failed = result.failed_block_ids || [];
    const blocks = p.blocks.filter((b) => failed.includes(b.id));
    const nums = blocks.map((b) => b.num);
    return '<section class="view reader-view">' +
      `<div class="view-heading"><div><p class="eyebrow">Повторная попытка · § ${p.num}</p><h1>Перечитайте ${listAbs(nums)}</h1><p class="lead">Порог 3 из 4 не пройден. Текст открыт ещё раз: прочитайте внимательно и ответьте на вопросы только по ${blocks.length === 1 ? 'этому абзацу' : 'этим абзацам'}.</p></div><div class="attempt-pill"><span>Порог</span><strong>3 из 4</strong><small>75%</small></div></div>` +
      `<article class="paper reread-paper"><div class="paper-topline"><span>Повторное чтение</span><span>§ ${p.num} · ${App.esc(p.title)}</span></div>` + blocks.map(readBlockHTML).join('') +
      `<div class="paper-cta reread-cta"><button class="link-danger" type="button" data-action="ask-surrender">Сдаться и перейти дальше</button><button class="btn btn-primary btn-lg" type="button" data-action="reread-done">Я перечитал(а). К вопросам ${App.arrow}</button></div></article>` +
      '<p class="soft-note">Правильные ответы по-прежнему не показываются. После отправки вы увидите только долю верных по каждому абзацу.</p></section>';
  };

  /* ---------- Quiz ---------- */
  function questionHTML(question, index, prefix, answers, isFinal) {
    const answer = answers[question.id];
    const letters = ['А', 'Б', 'В', 'Г', 'Д', 'Е'];
    const options = question.options.map((option, i) => {
      const id = `${prefix}_${question.id}_${option.id}`;
      return `<label class="option" for="${id}"><input id="${id}" type="radio" name="${prefix}_${question.id}" value="${option.id}" data-qid="${question.id}"${answer === option.id ? ' checked' : ''}><span class="opt-content"><span class="opt-key" aria-hidden="true">${letters[i]}</span><span class="opt-text">${App.esc(option.text)}</span></span></label>`;
    }).join('');
    const numLabel = isFinal ? `Вопрос ${question.number} из 12` : `Вопрос ${index} из ${question._blockSize}`;
    return `<fieldset class="question" data-qid="${question.id}"><legend class="question-legend"><span class="q-top"><span class="q-num">${numLabel}</span><span class="q-level"><span class="level-bars" aria-hidden="true">${App.bars(question.level, 4)}</span>${App.esc(question.level_label)}</span></span><span class="q-prompt">${App.esc(question.prompt)}</span></legend><div class="options">${options}</div></fieldset>`;
  }
  App.questionHTML = questionHTML;

  App.views.quiz = function () {
    const a = state.attempt; const rs = state.runState; const p = currentParagraph();
    if (!a) return '<section class="view"><div class="empty-note">Вопросы не загружены.</div></section>';
    const blocks = a.blocks.map((block) => {
      const questions = block.questions.map((q, i) => questionHTML({ ...q, _blockSize: block.questions.length }, i + 1, 'q', state.answers, false)).join('');
      return `<section class="quiz-block"><div class="quiz-block-head"><div><span class="block-tag">Абзац ${block.num} · ${App.esc(block.kicker)}</span><h2>${App.esc(block.title)}</h2></div><span class="attempt-tag">Попытка №${block.attempt_no}</span></div><p class="quiz-block-hint">4 вопроса · от узнавания к анализу · один верный вариант в каждом</p>${questions}</section>`;
    }).join('');
    const total = a.blocks.reduce((n, b) => n + b.questions.length, 0);
    return '<section class="view quiz-view">' +
      `<div class="quiz-head"><div><p class="eyebrow">${state.result ? 'Повторная проверка' : 'Проверка после чтения'} · § ${p ? p.num : ''}</p><h1>Вопросы к параграфу «${App.esc(p ? p.title : '')}»</h1><p class="lead">Вопросы идут по абзацам и становятся сложнее. Правильные ответы не показываются — только доля верных по каждому абзацу.</p></div><div class="quiz-counter" aria-live="polite"><strong id="answered-count">0</strong><span class="of">/ <span>${total}</span></span><small>отвечено</small></div></div>` +
      '<div class="quiz-note"><span class="quiz-note-mark" aria-hidden="true">i</span><p><strong>Без самопроверки.</strong> Правильные ответы не подсвечиваются. После отправки вы узнаете только, сколько верных ответов пришлось на каждый абзац.</p></div>' +
      '<form id="quiz-form" novalidate>' + blocks +
      `<div class="quiz-submit-panel"><div class="submit-copy"><strong>Ответы отправятся на проверку</strong><span>Правильные ответы не показываются — только результат по абзацам.</span><p id="quiz-error" class="form-error" role="alert" hidden></p></div><button class="btn btn-primary btn-lg" type="submit">Проверить ответы ${App.arrow}</button></div></form></section>`;
  };

  App.after.quiz = function () { S.updateCounter(); };

  S.updateCounter = () => {
    const node = document.getElementById('answered-count'); if (!node || !state.attempt) return;
    const qs = allQuestions(); const answered = qs.filter((q) => state.answers[q.id] !== undefined).length;
    node.textContent = String(answered);
  };

  S.answerChanged = (input) => {
    const qid = Number(input.getAttribute('data-qid')); const oid = Number(input.value);
    state.answers[qid] = oid;
    const fs = input.closest('fieldset.question'); if (fs) fs.classList.remove('is-unanswered');
    S.updateCounter();
    const err = document.getElementById('quiz-error') || document.getElementById('final-error');
    if (err && !err.hidden) { const missing = allQuestions().filter((q) => state.answers[q.id] === undefined).length; if (!missing) err.hidden = true; else if (state.attempt.stage !== 'final') err.textContent = `Ответьте на все вопросы: осталось ${missing}.`; }
    if (state.attempt && state.attempt.stage === 'final') {
      App.patch(`/attempts/${state.attempt.id}/draft`, { question_id: qid, option_id: oid })
        .then((res) => { if (res.expired) S.completeFinal(res.attempt); else if (res.remaining_seconds != null) S.syncTimer(res.remaining_seconds); })
        .catch((error) => { if (error.status === 409) S.resolveFinalAfterConflict(); else App.toast(App.errorText(error)); });
    }
  };

  S.startParagraph = async () => {
    const rs = state.runState; const p = currentParagraph();
    if (!p) { App.toast('Параграф не найден'); return; }
    try {
      const attempt = await App.post(`/runs/${rs.run.id}/paragraphs/${p.id}/attempts`);
      state.attempt = attempt; state.answers = {}; state.finalSubmitting = false;
      App.navigate('quiz');
    } catch (error) { App.toast(App.errorText(error)); }
  };

  S.submitQuiz = async () => {
    const qs = allQuestions(); const missing = qs.filter((q) => state.answers[q.id] === undefined);
    const error = document.getElementById('quiz-error');
    if (missing.length) {
      missing.forEach((q) => { const fs = document.querySelector(`fieldset.question[data-qid="${q.id}"]`); if (fs) fs.classList.add('is-unanswered'); });
      if (error) { error.hidden = false; error.textContent = `Ответьте на все вопросы: осталось ${missing.length}.`; }
      const first = document.querySelector('fieldset.question.is-unanswered');
      if (first) { first.scrollIntoView({ behavior: 'smooth', block: 'center' }); const radio = first.querySelector('input'); if (radio) radio.focus({ preventScroll: true }); }
      return;
    }
    try {
      const answers = qs.map((q) => ({ question_id: q.id, option_id: state.answers[q.id] }));
      const result = await App.post(`/attempts/${state.attempt.id}/submit`, { answers });
      state.result = result;
      state.runState = await App.get(`/runs/${state.runId}`);
      state.attempt = null; state.answers = {};
      App.navigate('attemptResult');
    } catch (error) { if (error.status === 401) return; App.toast(App.errorText(error)); }
  };

  App.views.attemptResult = function () {
    const r = state.result; const rs = state.runState;
    if (!r) return '<section class="view"><div class="empty-note">Результат не загружен.</div></section>';
    const p = currentParagraph() || (rs.paragraphs.find((item) => item.id === r.paragraph_id)) || rs.paragraphs[0];
    const failed = r.failed_block_ids || []; const allPassed = failed.length === 0;
    const nums = r.blocks.filter((b) => failed.includes(b.block_id)).map((b) => b.block_num);
    const last = rs.paragraphs.length && rs.run.stage === 'study' && rs.run.current_paragraph_id === p.id && !allPassed; // not used
    const title = allPassed ? (r.blocks.length === 1 ? 'Абзац засчитан' : r.blocks.length === 2 ? 'Оба абзаца засчитаны' : 'Все три абзаца засчитаны') : failed.length === 1 ? 'Один абзац нужно повторить' : failed.length === 2 ? 'Два абзаца нужно повторить' : 'Три абзаца нужно повторить';
    const cards = r.blocks.map((b) => {
      const need = Math.max(0, 3 - b.correct);
      return `<article class="score-card" style="--sc:${App.scoreColor(b.pct)}"><div class="score-card-top"><span>Абзац ${b.block_num} · ${App.esc(b.kicker)}</span><span class="score-state">${b.passed ? 'Порог пройден' : 'Ниже порога'}</span></div><div class="score-big">${b.correct}<span>из ${b.total}</span></div><div class="score-meta"><span>${b.percent}% верных</span><span>Попытка №${b.attempt_no}</span></div><div class="score-bar" aria-hidden="true"><i style="width:${b.percent}%"></i></div><p class="score-verdict">${b.passed ? 'Абзац засчитан: порог 3 из 4 пройден.' : `До порога не хватило ${need} ${App.plural(need, 'верного ответа', 'верных ответов', 'верных ответов')}.`}</p></article>`;
    }).join('');
    let actions; let note;
    if (!allPassed) {
      actions = `<button class="btn btn-primary btn-lg" type="button" data-action="retry-failed">Перечитать ${listAbs(nums)} и повторить ${App.arrow}</button><button class="btn btn-danger-soft" type="button" data-action="ask-surrender">Сдаться и перейти дальше</button>`;
      const passedNums = r.blocks.filter((b) => b.passed).map((b) => b.block_num);
      note = passedNums.length ? `${passedNums.length === 1 ? 'Абзац' : 'Абзацы'} ${passedNums.join(', ')} уже засчитан${passedNums.length > 1 ? 'ы' : ''}: назад вернутся только абзацы ниже порога.` : 'Можно повторять сколько угодно раз или сдаться и перейти дальше.';
    } else {
      actions = `<button class="btn btn-primary btn-lg" type="button" data-action="advance">${rs.run.stage === 'final_ready' || p.num >= rs.paragraphs.length ? 'К выходному тесту' : 'К параграфу ' + (p.num + 1)} ${App.arrow}</button>`;
      note = p.num >= rs.paragraphs.length ? 'Оба параграфа прочитаны и проверены. Впереди выходной тест: 12 вопросов и 15 минут.' : 'Все абзацы этого параграфа засчитаны. Они всё равно войдут в выходной тест.';
    }
    return '<section class="view result-view"><div class="view-heading"><div><p class="eyebrow">Проверка после чтения · § ' + p.num + ' · ' + App.esc(p.title) + '</p><h1>' + title + '</h1><p class="lead">' + (allPassed ? 'Порог 3 из 4 пройден. Правильные ответы не показываются — ниже только доля верных по каждому абзацу.' : 'Порог — не меньше 3 верных из 4 (75%). Ниже видно, сколько верных ответов пришлось на каждый абзац. Какие именно ответы неверны, не показывается.') + '</p></div></div>' +
      `<div class="score-grid" data-count="${r.blocks.length}">${cards}</div><div class="result-note"><span><strong>Правильные ответы не показываются.</strong> Видно только долю верных по каждому абзацу — этого достаточно, чтобы понять, что перечитать.</span></div><div class="result-actions">${actions}</div><p class="soft-note">${note}</p></section>`;
  };

  S.advance = async () => {
    try { state.runState = await App.post(`/runs/${state.runId}/advance`); state.result = null; S.routeRun(); }
    catch (error) { App.toast(App.errorText(error)); }
  };
  S.retryFailed = () => { App.navigate('reread'); };
  S.surrenderConfirmed = async () => {
    try { state.runState = await App.post(`/runs/${state.runId}/surrender`); state.result = null; S.routeRun(); }
    catch (error) { App.toast(App.errorText(error)); }
  };

  /* ---------- Final test ---------- */
  App.views.finalIntro = function () {
    const rs = state.runState; if (!rs) return '<section class="view"><div class="empty-note">Нет активной главы.</div></section>';
    const board = rs.paragraphs.map((p) => '<div class="board-group"><h3><span>§ ' + p.num + '</span>' + App.esc(p.title) + '</h3>' + p.blocks.map((b) => {
      const last = b.last_result; const color = last ? App.scoreColor(last.pct) : '#c9c2b6';
      return `<div class="board-item"><i class="board-dot" style="--c:${color}"></i><strong>Абзац ${b.num}</strong><span>попытка №${last ? last.block_attempt_no : 1}</span><span class="board-score">${last ? last.correct + ' / ' + last.total : '—'}</span></div>`;
    }).join('') + '</div>').join('');
    const minutes = Math.round((rs.chapter.final_time_seconds || 900) / 60);
    return '<section class="view final-intro-view"><div class="final-hero"><div><p class="eyebrow">Этап 02 · Выходной тест</p><h1>Оба параграфа позади.<br>Проверим главу целиком.</h1><p class="lead">Выходной тест состоит из 12 вопросов. Если последний ответ на вопрос из этапов был верным, вопрос останется; если неверным — его заменит близкий вопрос из того же абзаца. Что именно заменено, не показывается. На тест отводится ' + minutes + ' минут.</p><button class="btn btn-primary btn-lg" type="button" data-action="start-final">Начать выходной тест ' + App.arrow + '</button></div><aside class="final-board" aria-label="Результаты этапов по абзацам"><div class="board-head"><span>Перед выходным тестом</span><span>' + rs.paragraphs.reduce((n, p) => n + p.blocks.length, 0) + ' абзацев</span></div>' + board + '</aside></div>' +
      '<div class="final-rules"><div class="final-rule"><strong>12</strong><span>вопросов, по два на абзац</span></div><div class="final-rule"><strong>' + minutes + ' мин</strong><span>таймер первого прохода</span></div><div class="final-rule"><strong>75%</strong><span>порог выходного теста (9 из 12)</span></div><div class="final-rule"><strong>Без подсказок</strong><span>замены и правильные ответы скрыты</span></div></div>' +
      '<p class="final-footnote">Черновик ответов сохраняется на сервере после каждого выбора. Если время истечёт, тест завершится автоматически по сохранённым ответам, а оставшиеся вопросы будут засчитаны как неверные.</p></section>';
  };

  S.setFinalAttempt = (attempt) => {
    state.attempt = attempt;
    state.answers = {};
    Object.entries(attempt.draft || {}).forEach(([qid, oid]) => { state.answers[Number(qid)] = Number(oid); });
    state.finalSubmitting = false;
  };

  S.startFinal = async () => {
    try {
      const attempt = await App.post(`/runs/${state.runId}/final/start`);
      if (attempt.status === 'submitted') { S.completeFinal(attempt); return; }
      if (attempt.stage !== 'final') { App.toast('Не удалось начать выходной тест'); return; }
      S.setFinalAttempt(attempt); App.navigate('finalQuiz');
    } catch (error) { App.toast(App.errorText(error)); }
  };

  App.views.finalQuiz = function () {
    const a = state.attempt; if (!a) return '<section class="view"><div class="empty-note">Выходной тест не загружен.</div></section>';
    const questions = a.questions.map((q, i) => `<div class="final-question">${questionHTML(q, i + 1, 'f', state.answers, true)}</div>`).join('');
    const unanswered = a.questions.filter((q) => state.answers[q.id] === undefined).length;
    return '<section class="view quiz-view final-quiz-view"><div class="quiz-head"><div><p class="eyebrow">Этап 02 · Выходной тест</p><h1>Выходной тест главы</h1><p class="lead">12 вопросов по обоим параграфам. Вопросы идут от простого к сложному; правильные ответы и замены не показываются. Черновик сохраняется после каждого выбора.</p></div><div class="timer-box" id="timer-box"><div><small>Осталось времени</small><span class="timer-value" id="timer-value">' + App.fmtTime(a.remaining_seconds || 0) + '</span></div></div></div>' +
      '<div class="final-warning"><span><strong>Таймер уже идёт.</strong> На выходной тест отводится 15 минут. Когда время закончится, ответы отправятся автоматически; вопросы без ответа будут засчитаны как неверные.</span><span class="badge badge-violet">9 из 12 — порог 75%</span></div>' +
      '<form id="final-form" novalidate><div class="quiz-meta-row"><span class="field-hint">Отвечено: <strong id="answered-count">' + (a.questions.length - unanswered) + '</strong> из ' + a.questions.length + '</span><span class="field-hint">Можно изменить выбор до отправки</span></div>' + questions +
      `<div class="quiz-submit-panel"><div class="submit-copy"><strong>Завершить выходной тест?</strong><span>После отправки изменить ответы будет нельзя. Правильные ответы не показываются.</span><p id="final-error" class="form-error" role="alert" hidden></p></div><button class="btn btn-primary btn-lg" type="submit">Завершить тест ${App.arrow}</button></div></form></section>`;
  };

  S.syncTimer = (seconds) => { if (state.attempt) { state.finalDeadline = Date.now() + Math.max(0, seconds) * 1000; S.tickTimer(); } };
  S.tickTimer = () => {
    const box = document.getElementById('timer-box'); const node = document.getElementById('timer-value');
    if (!box || !node || !state.finalDeadline) return;
    const left = Math.max(0, Math.ceil((state.finalDeadline - Date.now()) / 1000));
    node.textContent = App.fmtTime(left); box.classList.toggle('is-warning', left <= 120);
    if (left <= 0 && !state.finalSubmitting && state.attempt && state.attempt.stage === 'final' && App.view === 'finalQuiz') S.submitFinal(true);
  };

  App.after.finalQuiz = function () {
    App.stopTimer();
    if (!state.attempt) return;
    state.finalDeadline = Date.now() + Math.max(0, state.attempt.remaining_seconds || 0) * 1000;
    S.tickTimer(); App.timerId = setInterval(S.tickTimer, 500);
  };

  S.resolveFinalAfterConflict = async () => {
    try {
      const attempt = await App.get(`/attempts/${state.attempt.id}`);
      if (attempt.status === 'submitted') S.completeFinal(attempt);
    } catch (error) { App.toast(App.errorText(error)); }
  };

  S.submitFinal = async (auto) => {
    if (!state.attempt || state.finalSubmitting) return;
    state.finalSubmitting = true; App.stopTimer();
    const qs = allQuestions();
    if (!auto) {
      const missing = qs.filter((q) => state.answers[q.id] === undefined).length;
      if (missing > 0) {
        const proceed = await new Promise((resolve) => {
          App.modalSubmit = { resolve };
          App.openModal('<button class="modal-close" type="button" data-action="close-modal" aria-label="Закрыть окно">×</button><p class="eyebrow">Завершение теста</p><h2>Отправить ответы?</h2><p class="modal-body">Без ответа осталось вопросов: ' + missing + '. Они будут засчитаны как неверные. После отправки изменить ответы будет нельзя.</p><div class="modal-actions"><button class="btn btn-secondary" type="button" data-action="close-modal" data-autofocus>Вернуться к вопросам</button><button class="btn btn-primary" type="button" data-action="modal-submit-confirm">Завершить тест</button></div>');
        });
        if (!proceed) { state.finalSubmitting = false; App.timerId = setInterval(S.tickTimer, 500); return; }
      }
    }
    try {
      const answers = qs.filter((q) => state.answers[q.id] !== undefined).map((q) => ({ question_id: q.id, option_id: state.answers[q.id] }));
      const result = await App.post(`/attempts/${state.attempt.id}/submit`, { answers });
      S.completeFinal(result);
    } catch (error) {
      state.finalSubmitting = false;
      if (error.status === 409) { await S.resolveFinalAfterConflict(); return; }
      App.toast(App.errorText(error));
      if (App.view === 'finalQuiz') App.timerId = setInterval(S.tickTimer, 500);
    }
  };

  S.completeFinal = (result) => {
    App.stopTimer(); state.finalSubmitting = true; state.result = result;
    if (result && result.timed_out) App.toast('Время вышло — тест завершён автоматически по сохранённым ответам');
    state.attempt = null; state.answers = {};
    App.navigate('finish', { runId: state.runId });
  };

  /* ---------- Finish / report ---------- */
  function finishHTML() {
    const report = state.report; if (!report) return '<section class="view"><div class="empty-note">Загружаем отчёт…</div></section>';
    const s = report.summary; const final = s.final; const blocks = report.blocks;
    const maxAttempts = s.max_attempts || 1;
    const selected = Math.max(1, Math.min(maxAttempts, state.selectedAttempt || 1));
    const attemptStats = [];
    let count = 0; let sum = 0;
    blocks.forEach((b) => { const item = b.history.find((h) => h.block_attempt_no === selected); if (item) { count += 1; sum += item.pct; } });
    const avgSelected = count ? Math.round((sum / count) * 100) : null;
    const tabs = Array.from({ length: maxAttempts }, (_, i) => i + 1).map((k) => {
      let c = 0; let sm = 0; blocks.forEach((b) => { const it = b.history.find((h) => h.block_attempt_no === k); if (it) { c += 1; sm += it.pct; } });
      return `<button class="attempt-tab" type="button" data-action="select-attempt" data-k="${k}" aria-pressed="${k === selected}">Попытка ${k} <small>${c ? Math.round((sm / c) * 100) + '%' : '—'}</small></button>`;
    }).join('');

    let heat = ''; let currentParagraph = null; const grid = [];
    function flushGrid() { if (grid.length) { heat += '<div class="heat-grid">' + grid.splice(0).join('') + '</div>'; } }
    blocks.forEach((b) => {
      if (b.paragraph_num !== currentParagraph) {
        flushGrid();
        heat += `<div class="heat-paragraph"><div class="heat-par-head"><span class="heat-par-num">§ ${b.paragraph_num}</span><h3>${App.esc(b.paragraph_title)}</h3></div>`;
        currentParagraph = b.paragraph_num;
        if (heat.lastIndexOf('</div>') < heat.length - 6) heat += '';
      }
      const item = b.history.find((h) => h.block_attempt_no === selected);
      const style = item ? ` style="--sc:${App.scoreColor(item.pct)};--tint:${App.tintColor(item.pct)}"` : '';
      const pips = b.history.map((h) => `<i class="history-pip${h.block_attempt_no === selected ? ' is-current' : ''}" style="--c:${App.scoreColor(h.pct)}" title="Попытка ${h.block_attempt_no}: ${h.correct} из ${h.total}"></i>`).join('');
      const score = item ? `${item.correct} из ${item.total} верных · ${item.percent}%` : 'В этой попытке абзац не отвечался';
      grid.push(`<article class="heat-block${item ? '' : ' is-missing'}"${style}><div class="heat-block-head"><span class="heat-label">Абзац ${b.block_num} · ${App.esc(b.kicker)}</span><span class="heat-history" role="img" aria-label="Все попытки: ${b.history.map((h) => h.correct + ' из ' + h.total).join(', ')}">${pips}</span></div><p>${App.esc(b.text)}</p><div class="heat-block-foot"><span class="heat-score">${score}</span><span>Попытка ${selected}</span></div></article>`);
    });
    if (blocks.length) {
      flushGrid(); heat += '</div>';
    } else { heat = ''; }
    // heat currently contains paragraph headers closed before grid; fix structure by rebuilding in valid order below.
    heat = '';
    const groups = [];
    blocks.forEach((b) => {
      let group = groups.find((g) => g.num === b.paragraph_num);
      if (!group) { group = { num: b.paragraph_num, title: b.paragraph_title, blocks: [] }; groups.push(group); }
      group.blocks.push(b);
    });
    heat = groups.map((group) => '<div class="heat-paragraph"><div class="heat-par-head"><span class="heat-par-num">§ ' + group.num + '</span><h3>' + App.esc(group.title) + '</h3></div><div class="heat-grid">' + group.blocks.map((b) => {
      const item = b.history.find((h) => h.block_attempt_no === selected);
      const style = item ? ` style="--sc:${App.scoreColor(item.pct)};--tint:${App.tintColor(item.pct)}"` : '';
      const pips = b.history.map((h) => `<i class="history-pip${h.block_attempt_no === selected ? ' is-current' : ''}" style="--c:${App.scoreColor(h.pct)}" title="Попытка ${h.block_attempt_no}: ${h.correct} из ${h.total}"></i>`).join('');
      const score = item ? `${item.correct} из ${item.total} верных · ${item.percent}%` : 'В этой попытке абзац не отвечался';
      return `<article class="heat-block${item ? '' : ' is-missing'}"${style}><div class="heat-block-head"><span class="heat-label">Абзац ${b.block_num} · ${App.esc(b.kicker)}</span><span class="heat-history" role="img" aria-label="Все попытки">${pips}</span></div><p>${App.esc(b.text)}</p><div class="heat-block-foot"><span class="heat-score">${score}</span><span>Попытка ${selected}</span></div></article>`;
    }).join('') + '</div></div>').join('');

    const summaryGroups = groups.map((group) => '<div class="summary-group"><h3><span>§ ' + group.num + '</span>' + App.esc(group.title) + '</h3>' + group.blocks.map((b) => {
      const last = b.last; const seq = b.history.map((h) => `<span class="seq-pill" style="--c:${App.scoreColor(h.pct)};--tint:${App.tintColor(h.pct, 0.2)}"><i></i>${h.correct}/${h.total}</span>`).join('<span class="seq-arrow" aria-hidden="true">→</span>');
      return `<div class="summary-row"><div class="summary-main"><span class="summary-name">Абзац ${b.block_num} · ${App.esc(b.kicker)}</span><div class="summary-seq">${seq}</div></div><div class="summary-last"><strong>${last ? last.percent + '%' : '—'}</strong><span>${last ? (last.pct >= 0.75 ? 'порог пройден' : 'ниже порога') : 'нет данных'}</span></div></div>`;
    }).join('') + '</div>').join('');

    const attemptRows = report.attempts.map((a) => `<tr><td>${a.stage === 'final' ? 'Выходной тест' : 'Параграф ' + (a.paragraph_id || '—')}</td><td>№${a.attempt_no}</td><td class="num">${a.total_correct} из ${a.total_questions} · ${a.percent}%</td><td>${a.timed_out ? 'время истекло' : '—'}</td><td>${App.fmtDate(a.submitted_at)}</td></tr>`).join('');
    const heatSummary = `Попытка <strong>${selected}</strong>: средний результат — <strong>${avgSelected === null ? '—' : avgSelected + '%'}</strong>. В этой итерации есть результат у <strong>${count} из ${blocks.length}</strong> абзацев${count < blocks.length ? '; у остальных ячейка заштрихована' : ''}.`;
    return '<section class="view finish-view"><header class="finish-hero"><p class="eyebrow">Этап 03 · Результат</p><h1>Глава пройдена.<br>Видно, как вы учились.</h1><p class="lead">Выходной тест завершён, результаты сохранены на сервере. Переключайте попытки на карте текста и сравнивайте, как менялись ответы и успеваемость.</p></header>' +
      '<section class="kpi-row" aria-label="Ключевые показатели">' +
        `<article class="kpi-card"><p class="kpi-label">Выходной тест</p><p class="kpi-value">${final.percent}%</p><p class="kpi-note">${final.correct} из ${final.total} · порог ${final.passed_percent}% ${final.passed ? 'пройден' : 'не пройден'}${final.timed_out ? ' · время истекло' : ''}</p></article>` +
        `<article class="kpi-card"><p class="kpi-label">Средний результат по абзацам</p><p class="kpi-value">${s.average_last_percent}%</p><p class="kpi-note">средний балл последних попыток шести абзацев</p></article>` +
        `<article class="kpi-card"><p class="kpi-label">Рост результата</p><p class="kpi-value">${App.fmtSigned(s.growth_percentage_points)} п.п.</p><p class="kpi-note">разница среднего балла между первой и последней попыткой</p></article>` +
        `<article class="kpi-card"><p class="kpi-label">Дополнительные попытки</p><p class="kpi-value">${s.extra_attempts}</p><p class="kpi-note">всего ${s.total_attempts} ${App.attemptWord(s.total_attempts)}: два параграфа, выходной тест и ${s.extra_attempts} сверх них</p></article>` +
      '</section>' +
      '<section class="panel heatmap-panel"><div class="panel-head"><div><p class="panel-kicker">Карта текста</p><h2>Одна глава — все попытки</h2><p class="panel-desc">Фон каждого абзаца показывает результат выбранной попытки. Переключайте итерации и смотрите, как красный сменяется фиолетовым.</p></div><div class="legend" aria-label="Шкала от красного к фиолетовому"><div class="legend-bar" aria-hidden="true"></div><div class="legend-labels" aria-hidden="true"><span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span></div><p class="legend-caption"><b>Красный</b> — все ответы неверные, <b>фиолетовый</b> — все верные.</p></div></div>' +
      '<div class="attempt-switcher"><span>Показать фон для попытки:</span><div class="attempt-tabs" role="group" aria-label="Выбор итерации">' + tabs + '</div></div><p class="attempt-summary">' + heatSummary + '</p><div class="heatmap-text">' + heat + '</div><p class="heat-footnote">Цветные штрихи справа от названия абзаца — все его попытки по порядку; выбранная итерация обведена. Штриховка означает, что в этой итерации абзац не отвечался.</p></section>' +
      '<section class="panel chart-panel"><div class="chart-head"><div><p class="panel-kicker">Динамика</p><h2>Успеваемость против количества попыток</h2><p class="panel-desc">По горизонтали — номер попытки абзаца, по вертикали — доля верных ответов. Тонкие линии — шесть абзацев, толстая — средний балл по абзацам, у которых есть эта попытка.</p></div><div class="corr-box"><span class="corr-label">Корреляция Пирсона</span><strong class="corr-value">' + App.fmtR(report.chart.pearson_r) + '</strong><span class="corr-text">' + App.esc(report.chart.interpretation) + '</span></div></div><div class="chart-legend" aria-hidden="true"><span><i class="lg-line"></i>Средний балл</span><span><i class="lg-line is-thin"></i>Отдельные абзацы</span><span><i class="lg-line is-dash"></i>Порог 75%</span></div><div class="chart-wrap" id="chart-wrap"><div class="chart-tooltip" id="chart-tooltip" hidden></div><div id="chart"></div></div><p class="chart-caption">Коэффициент корреляции Пирсона связывает номер попытки абзаца и долю верных ответов по всем попыткам. Он показывает тесноту и направление связи в ваших данных и не доказывает причинную зависимость.</p></section>' +
      '<section class="panel summary-panel"><div class="panel-head"><div><p class="panel-kicker">По абзацам</p><h2>Что получилось в каждой попытке</h2><p class="panel-desc">Цепочка меток показывает результаты попыток слева направо. Последняя метка определяет итог абзаца.</p></div></div>' + summaryGroups + '</section>' +
      `<section class="panel"><div class="panel-head"><div><p class="panel-kicker">Таблица попыток</p><h2>Все этапы прохождения</h2></div></div><div class="table-scroll"><table class="data-table"><thead><tr><th>Этап</th><th>Попытка</th><th>Результат</th><th>Таймер</th><th>Отправлено</th></tr></thead><tbody>${attemptRows}</tbody></table></div></section>` +
      '<div class="finish-actions"><button class="btn btn-primary" type="button" data-action="download-report">Скачать отчёт (JSON)</button><button class="btn btn-secondary" type="button" data-action="restart-chapter">Пройти главу заново</button><button class="btn btn-ghost" type="button" data-action="go-dashboard">В личный кабинет</button></div></section>';
  }

  App.views.finish = function () {
    if (!state.report) return '<section class="view"><div class="empty-note">Загружаем отчёт…</div></section>';
    return finishHTML();
  };

  App.after.finish = async function (params) {
    if (!state.report) {
      try {
        state.runId = params.runId || state.runId;
        state.report = await App.get(`/runs/${state.runId}/results`);
        state.selectedAttempt = 1;
        document.getElementById('app').innerHTML = finishHTML();
      } catch (error) { App.toast(App.errorText(error)); S.goDashboard(); return; }
    }
    App.charts.draw(state.report.chart);
  };

  S.drawFinishChart = () => { if (state.report && document.getElementById('chart-wrap')) App.charts.draw(state.report.chart); };

  S.selectAttempt = (k) => {
    if (!state.report) return;
    state.selectedAttempt = Number(k);
    const main = document.getElementById('app'); const y = window.scrollY;
    main.innerHTML = finishHTML(); App.charts.draw(state.report.chart); window.scrollTo(0, y);
    const tab = main.querySelector(`[data-action="select-attempt"][data-k="${k}"]`); if (tab) tab.focus({ preventScroll: true });
  };

  S.restartConfirmed = async () => {
    const chapterId = (state.report && state.report.run.chapter_id) || (state.runState && state.runState.chapter.id);
    if (!chapterId) { S.goDashboard(); return; }
    state.report = null; state.result = null;
    await S.startChapter(chapterId);
  };

  S.downloadReport = () => {
    if (!state.report) return;
    try {
      const blob = new Blob([JSON.stringify(state.report, null, 2)], { type: 'application/json;charset=utf-8' });
      const url = URL.createObjectURL(blob); const link = document.createElement('a');
      link.href = url; link.download = `spektr-otchet-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1200);
      App.toast('Отчёт сохранён в загрузки');
    } catch (error) { App.toast('Не удалось сохранить файл в этом окне'); }
  };
})();
