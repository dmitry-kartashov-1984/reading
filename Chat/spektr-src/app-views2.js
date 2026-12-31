(function () {
  'use strict';
  const K = window.SpektrApp;
  const DATA = window.SPEKTR;

  K.views.attemptResult = function () {
    const state = K.state;
    const result = state.lastResult;
    if (!result) return K.views.read();

    const paragraph = K.paragraphs[result.paragraphIndex];
    const failedCount = result.failed.length;
    const allPassed = failedCount === 0;
    const failedIds = result.failed.slice();
    const failedNums = failedIds.map(function (id) { return K.byId[id].num; });
    const isRepeat = result.items.some(function (item) { return item.attempt > 1; });

    let stageLabel;
    if (state.stage === 'final') stageLabel = 'Контрольный круг';
    else stageLabel = isRepeat ? 'Повторная проверка' : 'Проверка после чтения';

    let title;
    if (allPassed) {
      title = result.items.length === 1 ? 'Абзац засчитан' : result.items.length === 2 ? 'Оба абзаца засчитаны' : 'Все три абзаца засчитаны';
    } else if (failedCount === 1) title = 'Один абзац нужно повторить';
    else if (failedCount === 2) title = 'Два абзаца нужно повторить';
    else title = 'Три абзаца нужно повторить';

    let lead;
    if (allPassed) {
      lead = state.stage === 'study' && state.paragraphIndex === K.paragraphs.length - 1
        ? 'Порог 3 из 4 пройден. Вы прочитали все три параграфа — впереди контрольный круг по всей главе. Правильные ответы не показываются.'
        : 'Порог 3 из 4 пройден. Правильные ответы не показываются — ниже только доля верных по каждому абзацу.';
    } else {
      lead = 'Порог — не меньше 3 верных из 4 (75%). Ниже видно, сколько верных ответов пришлось на каждый абзац. Какие именно ответы неверны, не показывается.';
    }

    const cards = result.items.map(function (item) {
      const entry = K.byId[item.blockId];
      const need = Math.max(0, K.CFG.passCorrect - item.correct);
      const verdict = item.passed
        ? 'Абзац засчитан: порог 3 из 4 пройден.'
        : 'До порога не хватило ' + need + ' ' + K.plural(need, 'верного ответа', 'верных ответов', 'верных ответов') + '.';

      return '<article class="score-card" style="--sc:' + K.scoreColor(item.pct) + '">' +
        '<div class="score-card-top"><span>Абзац ' + entry.num + ' · ' + entry.kicker.name + '</span><span class="score-state">' + (item.passed ? 'Порог пройден' : 'Ниже порога') + '</span></div>' +
        '<div class="score-big">' + item.correct + '<span>из ' + item.total + '</span></div>' +
        '<div class="score-meta"><span>' + K.fmtPct(item.pct) + '% верных</span><span>Попытка №' + item.attempt + '</span></div>' +
        '<div class="score-bar" aria-hidden="true"><i style="width:' + K.fmtPct(item.pct) + '%"></i></div>' +
        '<p class="score-verdict">' + verdict + '</p>' +
      '</article>';
    }).join('');

    let actions;
    let note;
    if (!allPassed) {
      const retryLabel = 'Перечитать ' + K.listAbs(failedNums) + ' и повторить';
      actions = '<button class="btn btn-primary btn-lg" type="button" data-action="retry-failed">' + retryLabel + ' ' + K.arrow + '</button>' +
        '<button class="btn btn-danger-soft" type="button" data-action="ask-surrender">' + K.esc(K.surrenderAdvanceLabel()) + '</button>';

      if (failedCount < result.items.length) {
        const passedNums = result.items.filter(function (item) { return item.passed; }).map(function (item) { return K.byId[item.blockId].num; });
        note = K.capitalize(K.listAbs(passedNums)) + ' уже засчитан' + (passedNums.length > 1 ? 'ы' : '') + ': назад вернутся только абзацы ниже порога.';
        if (state.stage === 'study') note += ' В контрольном круге в конце главы все абзацы встретятся снова.';
      } else {
        note = state.stage === 'study'
          ? 'Можно повторять сколько угодно раз или сдаться и перейти дальше: в контрольном круге в конце главы эти абзацы встретятся снова.'
          : 'Можно повторять сколько угодно раз или сдаться и завершить этот этап: непройденные абзацы останутся ниже порога.';
      }
    } else {
      actions = '<button class="btn btn-primary btn-lg" type="button" data-action="advance">' + K.esc(K.nextPrimaryLabel()) + ' ' + K.arrow + '</button>';
      if (state.stage === 'study') {
        note = state.paragraphIndex < K.paragraphs.length - 1
          ? 'Все абзацы этого параграфа засчитаны. Они всё равно войдут в контрольный круг в конце главы.'
          : 'Все параграфы прочитаны и проверены. Контрольный круг заново пройдёт по всем девяти абзацам.';
      } else {
        note = state.paragraphIndex < K.paragraphs.length - 1
          ? 'Контрольный круг по параграфу завершён. Дальше — следующий параграф, без чтения перед ответами.'
          : 'Это последний параграф контрольного круга. Дальше откроется карта главы, график и итоговые показатели.';
      }
    }

    return '<section class="view result-view">' +
      '<div class="view-heading">' +
        '<div>' +
          '<p class="eyebrow">' + stageLabel + ' · § ' + paragraph.num + ' · ' + K.esc(paragraph.title) + '</p>' +
          '<h1>' + title + '</h1>' +
          '<p class="lead">' + lead + '</p>' +
        '</div>' +
      '</div>' +
      '<div class="score-grid" data-count="' + result.items.length + '">' + cards + '</div>' +
      '<div class="result-note"><span><strong>Правильные ответы не показываются.</strong> Видно только долю верных по каждому абзацу — этого достаточно, чтобы понять, что перечитать.</span></div>' +
      '<div class="result-actions">' + actions + '</div>' +
      '<p class="soft-note">' + note + '</p>' +
    '</section>';
  };

  K.views.finalIntro = function () {
    const blocksTotal = K.blocks.length;
    const questionTotal = K.allQuestionCount();
    const state = K.state;

    const board = K.paragraphs.map(function (paragraph) {
      const items = paragraph.blocks.map(function (block) {
        const entry = K.byId[block.id];
        const last = K.lastAttempt(block.id);
        const color = last ? K.scoreColor(last.pct) : '#c9c2b6';
        const score = last ? last.correct + ' / ' + last.total : '—';
        return '<div class="board-item"><i class="board-dot" style="--c:' + color + '"></i><strong>Абзац ' + entry.num + '</strong><span>попытка №' + (last ? last.attempt : 1) + '</span><span class="board-score">' + score + '</span></div>';
      }).join('');
      return '<div class="board-group"><h3><span>§ ' + paragraph.num + '</span>' + K.esc(paragraph.title) + '</h3>' + items + '</div>';
    }).join('');

    return '<section class="view final-intro-view">' +
      '<div class="final-hero">' +
        '<div>' +
          '<p class="eyebrow">Этап 02 · Контрольный круг</p>' +
          '<h1>Глава прочитана.<br>Проверим её целиком.</h1>' +
          '<p class="lead">Вы прошли все три параграфа. Теперь те же абзацы и вопросы ждут ещё раз — подряд, без чтения перед первым ответом. Правила те же: порог 3 из 4, ответы не показываются, непройденный абзац открывается снова.</p>' +
          '<button class="btn btn-primary btn-lg" type="button" data-action="start-final">Начать контрольный круг ' + K.arrow + '</button>' +
        '</div>' +
        '<aside class="final-board" aria-label="Результаты первого прохождения по абзацам">' +
          '<div class="board-head"><span>Перед контрольным кругом</span><span>' + blocksTotal + ' абзацев</span></div>' +
          board +
        '</aside>' +
      '</div>' +
      '<div class="final-rules">' +
        '<div class="final-rule"><strong>' + questionTotal + '</strong><span>вопросов за полный круг</span></div>' +
        '<div class="final-rule"><strong>12</strong><span>вопросов в каждом параграфе</span></div>' +
        '<div class="final-rule"><strong>3 из 4</strong><span>порог для каждого абзаца</span></div>' +
        '<div class="final-rule"><strong>Без подсказок</strong><span>правильные ответы не показываются</span></div>' +
      '</div>' +
      '<p class="final-footnote">На карточках справа — ваш последний результат по каждому абзацу после первого прохождения. Контрольный круг добавит следующую попытку для всех девяти абзацев: именно её цвет вы увидите на итоговой карте главы.</p>' +
    '</section>';
  };
})();
