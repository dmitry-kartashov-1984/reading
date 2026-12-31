(function () {
  'use strict';
  const K = window.SpektrApp;
  const DATA = window.SPEKTR;

  function bars(count, total, className) {
    const items = [];
    for (let i = 1; i <= total; i += 1) {
      items.push('<i' + (i <= count ? ' class="' + (className || 'is-on') + '"' : '') + '></i>');
    }
    return items.join('');
  }
  K.levelBarsHTML = bars;

  function readBlockHTML(blockId) {
    const entry = K.byId[blockId];
    const block = entry.block;
    return '<section class="read-block" data-block="' + block.id + '">' +
      '<div class="read-block-meta">' +
        '<span class="read-num" aria-hidden="true">0' + entry.num + '</span>' +
        '<div>' +
          '<span class="block-kicker">Абзац ' + entry.num + ' · ' + entry.kicker.name + '</span>' +
          '<span class="complexity-bars" aria-hidden="true">' + bars(entry.kicker.bars, 5) + '</span>' +
        '</div>' +
      '</div>' +
      '<p>' + K.esc(block.text) + '</p>' +
    '</section>';
  }

  K.views.start = function () {
    const blockCount = K.blocks.length;
    const questionCount = K.allQuestionCount();
    const paragraphCount = K.paragraphs.length;

    return '<section class="view start-view">' +
      '<div class="cover">' +
        '<div class="cover-copy">' +
          '<p class="eyebrow">' + K.esc(DATA.chapterLabel) + '</p>' +
          '<h1 class="cover-title">Почему небо<br><span class="c-blue">синее</span>, а закат<br><span class="c-red">красный</span></h1>' +
          '<p class="cover-lead">Глава-тренажёр о том, как свет становится цветом. Читайте параграфы, отвечайте на вопросы по абзацам и смотрите, как ваш результат меняется от попытки к попытке.</p>' +
          '<div class="cover-actions">' +
            '<button class="btn btn-primary btn-lg" type="button" data-action="start">Начать главу ' + K.arrow + '</button>' +
            '<div class="cover-meta"><span>≈ 25–35 минут</span><span>прогресс сохраняется в браузере</span></div>' +
          '</div>' +
          '<dl class="cover-facts">' +
            '<div class="cover-fact"><dt>' + paragraphCount + '</dt><dd>параграфа</dd></div>' +
            '<div class="cover-fact"><dt>' + blockCount + '</dt><dd>абзацев</dd></div>' +
            '<div class="cover-fact"><dt>' + questionCount + '</dt><dd>вопросов</dd></div>' +
          '</dl>' +
        '</div>' +
        '<aside class="cover-art" aria-label="Схема: солнечный луч входит в атмосферу и распадается на спектр">' +
          '<div class="art-frame">' +
            '<svg viewBox="0 0 520 560" role="img" aria-label="Солнце, белый луч и пять цветных дуг рассеянного света над линией горизонта">' +
              '<defs>' +
                '<radialGradient id="sun-glow" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#F5B55C" stop-opacity=".55"/><stop offset="1" stop-color="#F5B55C" stop-opacity="0"/></radialGradient>' +
              '</defs>' +
              '<rect width="520" height="560" fill="#171622"/>' +
              '<g opacity=".07" stroke="#fff" stroke-width="1"><path d="M90 0V560M180 0V560M270 0V560M360 0V560M450 0V560M0 100H520M0 200H520M0 300H520M0 400H520"/></g>' +
              '<text x="34" y="46" fill="#948DA8" font-size="11" letter-spacing="2.2" font-family="Segoe UI, Arial, sans-serif">ГЛАВА 01 / ОПТИКА</text>' +
              '<text x="486" y="46" text-anchor="end" fill="#948DA8" font-size="11" letter-spacing="1.2" font-family="Cascadia Mono, Consolas, monospace">380—740 нм</text>' +
              '<circle cx="382" cy="156" r="132" fill="url(#sun-glow)"/>' +
              '<circle cx="382" cy="156" r="78" fill="none" stroke="#F4B35B" stroke-opacity=".22"/>' +
              '<circle cx="382" cy="156" r="56" fill="#F4B35B"/>' +
              '<g fill="none" stroke-width="3.2" stroke-linecap="round">' +
                '<path d="M340 197 C250 255 210 340 248 472" stroke="#C93630"/>' +
                '<path d="M330 187 C223 252 184 345 220 472" stroke="#E0583F"/>' +
                '<path d="M320 177 C196 249 158 350 192 472" stroke="#D65E77"/>' +
                '<path d="M310 167 C169 246 132 355 164 472" stroke="#9A58D6"/>' +
                '<path d="M300 157 C142 243 106 360 136 472" stroke="#B7A4FF"/>' +
              '</g>' +
              '<path d="M382 156 L252 336" fill="none" stroke="#FCFAF5" stroke-width="3.5" stroke-linecap="round"/>' +
              '<circle cx="252" cy="336" r="19" fill="#FCFAF5" fill-opacity=".12"/>' +
              '<circle cx="252" cy="336" r="6" fill="#FCFAF5"/>' +
              '<path d="M0 480 Q260 424 520 480 L520 560 L0 560 Z" fill="#0D0C15"/>' +
              '<path d="M0 480 Q260 424 520 480" fill="none" stroke="#4B4661" stroke-width="1.5"/>' +
              '<text x="486" y="538" text-anchor="end" fill="#5E5877" font-size="10" letter-spacing="1.4" font-family="Cascadia Mono, Consolas, monospace">СПЕКТР · 5 ЦВЕТОВ</text>' +
            '</svg>' +
          '</div>' +
          '<div class="art-note"><strong>I ∝ 1/λ⁴</strong><span>закон Рэлея: короткие волны рассеиваются сильнее</span></div>' +
        '</aside>' +
      '</div>' +

      '<section class="how" aria-labelledby="how-title">' +
        '<div class="section-heading"><p class="eyebrow">Как устроено занятие</p><h2 id="how-title">Три круга внимания к одному тексту</h2></div>' +
        '<div class="how-grid">' +
          '<article class="how-step">' +
            '<span class="step-num">01</span>' +
            '<h3>Читаете параграф</h3>' +
            '<p>В каждом параграфе три абзаца. Сложность растёт от первого к третьему, но внутри одного абзаца остаётся одинаковой.</p>' +
            '<div class="mini-ladder" aria-hidden="true"><div class="mini-ladder-row is-on"><i></i><i></i><i></i></div><div class="mini-ladder-row is-on"><i></i><i></i><i></i></div><div class="mini-ladder-row is-on"><i></i><i></i><i></i></div></div>' +
          '</article>' +
          '<article class="how-step">' +
            '<span class="step-num">02</span>' +
            '<h3>Отвечаете без подсказок</h3>' +
            '<p>После параграфа — 12 вопросов, по четыре на абзац. Сложность вопросов растёт, а правильные ответы не показываются: вы видите только долю верных по каждому абзацу.</p>' +
          '</article>' +
          '<article class="how-step">' +
            '<span class="step-num">03</span>' +
            '<h3>Возвращаетесь или идёте дальше</h3>' +
            '<p>Меньше трёх верных из четырёх — абзац открывается снова. Можно повторять до порога или сдаться. В конце главы — контрольный круг по всем абзацам, цветная карта попыток и график.</p>' +
          '</article>' +
        '</div>' +
        '<aside class="rule-note">' +
          '<span class="rule-badge">3 из 4</span>' +
          '<p><strong>Порог прохождения абзаца — 75%.</strong> Правильные ответы не раскрываются. Итоговый контрольный круг проходит по всем девяти абзацам ещё раз — и добавляет новые точки на график.</p>' +
        '</aside>' +
      '</section>' +
    '</section>';
  };

  K.views.read = function () {
    const state = K.state;
    const paragraph = K.paragraphs[state.paragraphIndex];
    const ladder = DATA.KICKERS.map(function (kicker, index) {
      return '<li class="ladder-item">' +
        '<span class="ladder-rank">0' + (index + 1) + '</span>' +
        '<div><span class="ladder-bars" aria-hidden="true">' + bars(kicker.bars, 5) + '</span>' +
        '<strong>' + kicker.name + '</strong><small>' + kicker.note + '</small></div>' +
      '</li>';
    }).join('');

    const track = K.paragraphs.map(function (_, index) {
      const cls = index === state.paragraphIndex ? 'is-active' : index < state.paragraphIndex ? 'is-done' : '';
      return '<i class="' + cls + '"></i>';
    }).join('');

    const blocks = paragraph.blocks.map(function (block) { return readBlockHTML(block.id); }).join('');

    return '<section class="view reader-view">' +
      '<div class="view-heading">' +
        '<div>' +
          '<p class="eyebrow">Чтение главы · Параграф ' + paragraph.num + ' из ' + K.paragraphs.length + '</p>' +
          '<h1>' + K.esc(paragraph.title) + '</h1>' +
          '<p class="lead">' + K.esc(paragraph.lead) + '</p>' +
        '</div>' +
        '<div class="para-track" role="img" aria-label="Параграф ' + paragraph.num + ' из ' + K.paragraphs.length + '">' + track + '</div>' +
      '</div>' +
      '<div class="reader-layout">' +
        '<aside class="reader-rail" aria-label="Сложность текста">' +
          '<div class="rail-card">' +
            '<span class="rail-kicker">Сложность текста</span>' +
            '<ol class="ladder-vertical">' + ladder + '</ol>' +
            '<p class="rail-hint">От абзаца к абзацу текст становится сложнее. Внутри одного абзаца уровень всё время одинаковый.</p>' +
          '</div>' +
          '<div class="rail-meta"><span>3 абзаца</span><span>12 вопросов</span><span>порог 3 из 4</span></div>' +
        '</aside>' +
        '<article class="paper reading-paper">' +
          '<div class="paper-topline"><span>Текст параграфа</span><span>' + paragraph.num + ' / ' + K.paragraphs.length + '</span></div>' +
          blocks +
          '<div class="paper-cta">' +
            '<div class="paper-cta-copy"><strong>Текст прочитан?</strong><span>Дальше — 12 вопросов по трём абзацам. Отвечать можно, не возвращаясь к тексту.</span></div>' +
            '<button class="btn btn-primary btn-lg" type="button" data-action="to-quiz">Перейти к вопросам ' + K.arrow + '</button>' +
          '</div>' +
        '</article>' +
      '</div>' +
    '</section>';
  };

  K.views.reread = function () {
    const state = K.state;
    const paragraph = K.paragraphs[state.paragraphIndex];
    const nums = state.queue.map(function (id) { return K.byId[id].num; });
    const heading = state.queue.length === 1
      ? 'Перечитайте ' + K.listAbs(nums)
      : 'Перечитайте ' + K.listAbs(nums);
    const blocks = state.queue.map(readBlockHTML).join('');

    return '<section class="view reader-view">' +
      '<div class="view-heading">' +
        '<div>' +
          '<p class="eyebrow">' + (state.stage === 'final' ? 'Контрольный круг' : 'Повторная попытка') + ' · § ' + paragraph.num + '</p>' +
          '<h1>' + heading + '</h1>' +
          '<p class="lead">Порог 3 из 4 не пройден. Текст открыт ещё раз: прочитайте внимательно и ответьте на вопросы только по ' + (state.queue.length === 1 ? 'этому абзацу' : 'этим абзацам') + '.</p>' +
        '</div>' +
        '<div class="attempt-pill"><span>Порог</span><strong>3 из 4</strong><small>75%</small></div>' +
      '</div>' +
      '<article class="paper reread-paper">' +
        '<div class="paper-topline"><span>Повторное чтение</span><span>§ ' + paragraph.num + ' · ' + K.esc(paragraph.title) + '</span></div>' +
        blocks +
        '<div class="paper-cta reread-cta">' +
          '<button class="link-danger" type="button" data-action="ask-surrender">' + K.esc(K.surrenderAdvanceLabel()) + '</button>' +
          '<button class="btn btn-primary btn-lg" type="button" data-action="reread-done">Я перечитал(а). К вопросам ' + K.arrow + '</button>' +
        '</div>' +
      '</article>' +
      '<p class="soft-note">Правильные ответы по-прежнему не показываются. После отправки вы увидите только долю верных ответов по каждому абзацу.</p>' +
    '</section>';
  };

  function questionHTML(question, attemptNo, draft) {
    const level = question._level;
    const order = K.optionOrder(question, attemptNo);
    const letters = ['А', 'Б', 'В', 'Г', 'Д', 'Е'];
    const options = order.map(function (originalIndex, displayIndex) {
      const option = question.options[originalIndex];
      const checked = draft[question.id] === originalIndex ? ' checked' : '';
      const inputId = 'q_' + question.id + '_' + originalIndex;
      return '<label class="option" for="' + inputId + '">' +
        '<input id="' + inputId + '" type="radio" name="' + question.id + '" value="' + originalIndex + '" data-q="' + question.id + '"' + checked + '>' +
        '<span class="opt-content"><span class="opt-key" aria-hidden="true">' + letters[displayIndex] + '</span><span class="opt-text">' + K.esc(option.text) + '</span></span>' +
      '</label>';
    }).join('');

    return '<fieldset class="question" data-q="' + question.id + '" data-block="' + question._blockId + '">' +
      '<legend class="question-legend">' +
        '<span class="q-top">' +
          '<span class="q-num">Вопрос ' + question._num + ' из ' + K.CFG.perBlock + '</span>' +
          '<span class="q-level"><span class="level-bars" aria-hidden="true">' + bars(level.bars, 4) + '</span>' + level.name + '</span>' +
        '</span>' +
        '<span class="q-prompt">' + K.esc(question.prompt) + '</span>' +
      '</legend>' +
      '<div class="options">' + options + '</div>' +
    '</fieldset>';
  }

  K.views.quiz = function () {
    const state = K.state;
    const paragraph = K.paragraphs[state.paragraphIndex];
    const isRetry = !!(state.lastResult && state.lastResult.failed && state.lastResult.failed.length);
    const stageLabel = state.stage === 'final' ? 'Контрольный круг' : 'Проверка после чтения';
    const totalQuestions = state.queue.reduce(function (sum, id) { return sum + K.byId[id].block.questions.length; }, 0);

    let lead;
    if (isRetry) {
      lead = 'Повторная попытка: вопросы только по непройденным абзацам. Внутри каждого блока сложность снова растёт от узнавания к анализу.';
    } else if (state.stage === 'final') {
      lead = 'Все три абзаца параграфа — ещё раз, без чтения перед ответами. Вопросы идут по абзацам и становятся сложнее.';
    } else {
      lead = 'Три абзаца, двенадцать вопросов. Сложность растёт от первого абзаца к третьему, а внутри каждого блока — от узнавания к анализу.';
    }

    const blocks = state.queue.map(function (blockId) {
      const entry = K.byId[blockId];
      const block = entry.block;
      const attemptNo = K.nextAttemptNo(blockId);
      const questions = block.questions.map(function (question) { return questionHTML(question, attemptNo, state.draft); }).join('');

      return '<section class="quiz-block" data-block="' + block.id + '">' +
        '<div class="quiz-block-head">' +
          '<div><span class="block-tag">Абзац ' + entry.num + ' · ' + entry.kicker.name + '</span><h2>' + K.esc(block.title) + '</h2></div>' +
          '<span class="attempt-tag">Попытка №' + attemptNo + '</span>' +
        '</div>' +
        '<p class="quiz-block-hint">4 вопроса · от узнавания к анализу · один верный вариант в каждом</p>' +
        questions +
      '</section>';
    }).join('');

    return '<section class="view quiz-view">' +
      '<div class="quiz-head">' +
        '<div>' +
          '<p class="eyebrow">' + stageLabel + ' · § ' + paragraph.num + '</p>' +
          '<h1>Вопросы к параграфу «' + K.esc(paragraph.title) + '»</h1>' +
          '<p class="lead">' + lead + '</p>' +
        '</div>' +
        '<div class="quiz-counter" aria-live="polite"><strong id="answered-count">0</strong><span class="of">/ <span id="total-count">' + totalQuestions + '</span></span><small>отвечено</small></div>' +
      '</div>' +
      '<div class="quiz-note"><span class="quiz-note-mark" aria-hidden="true">i</span><p><strong>Без самопроверки.</strong> Правильные ответы не подсвечиваются. После отправки вы узнаете только, сколько верных ответов пришлось на каждый абзац.</p></div>' +
      '<form id="quiz-form" novalidate>' +
        blocks +
        '<div class="quiz-submit-panel">' +
          '<div class="submit-copy"><strong>Ответы отправятся на проверку</strong><span>Правильные ответы не показываются — только результат по абзацам.</span><p id="quiz-error" class="form-error" role="alert" hidden></p></div>' +
          '<button class="btn btn-primary btn-lg" type="submit" id="submit-quiz">Проверить ответы ' + K.arrow + '</button>' +
        '</div>' +
      '</form>' +
    '</section>';
  };
})();
