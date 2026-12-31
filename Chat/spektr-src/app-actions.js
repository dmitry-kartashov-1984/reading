(function () {
  'use strict';
  const K = window.SpektrApp;
  const CFG = K.CFG;

  function paragraphIds(paragraph) {
    return paragraph.blocks.map(function (block) { return block.id; });
  }

  K.surrenderAdvanceLabel = function () {
    const state = K.state;
    const last = state.paragraphIndex >= K.paragraphs.length - 1;
    if (!last) return 'Сдаться и перейти к § ' + K.paragraphs[state.paragraphIndex + 1].num;
    if (state.stage === 'study') return 'Сдаться и перейти к контрольному кругу';
    return 'Сдаться и завершить главу';
  };

  K.nextPrimaryLabel = function () {
    const state = K.state;
    const last = state.paragraphIndex >= K.paragraphs.length - 1;
    if (state.stage === 'study') {
      if (!last) return 'К параграфу ' + K.paragraphs[state.paragraphIndex + 1].num;
      return 'К контрольному кругу';
    }
    if (!last) return 'К параграфу ' + K.paragraphs[state.paragraphIndex + 1].num + ' контрольного круга';
    return 'Открыть карту главы';
  };

  K.getSurrenderInfo = function () {
    const state = K.state;
    const last = state.paragraphIndex >= K.paragraphs.length - 1;
    const nextParagraph = K.paragraphs[state.paragraphIndex + 1];
    const where = state.stage === 'final' ? ' в рамках контрольного круга' : '';

    if (!last) {
      return {
        title: 'Перейти к параграфу ' + nextParagraph.num + '?',
        body: 'Непройденные абзацы останутся без зачёта. Вы перейдёте к § ' + nextParagraph.num + ' «' + nextParagraph.title + '»' + where + '.' +
          (state.stage === 'study' ? ' В конце главы эти абзацы всё равно войдут в контрольный круг.' : ''),
        confirmLabel: 'Сдаться и перейти'
      };
    }
    if (state.stage === 'study') {
      return {
        title: 'Перейти к контрольному кругу?',
        body: 'Непройденные абзацы останутся без зачёта. Сейчас начнётся контрольный круг по всей главе — там эти абзацы встретятся снова.',
        confirmLabel: 'Сдаться и перейти'
      };
    }
    return {
      title: 'Завершить главу?',
      body: 'Непройденные абзацы останутся ниже порога. После завершения откроется карта попыток, график и итоговые показатели.',
      confirmLabel: 'Сдаться и завершить'
    };
  };

  K.startNewChapter = function () {
    K.state = K.freshState();
    K.state.screen = 'read';
    K.state.stage = 'study';
    K.state.paragraphIndex = 0;
    K.state.startedAt = new Date().toISOString();
    K.renderApp(true);
  };

  K.resetAll = function () {
    K.state = K.freshState();
    K.clearSavedState();
    K.renderApp(true);
    K.toast('Начали главу заново');
  };

  K.toQuizFromRead = function () {
    const state = K.state;
    const paragraph = K.paragraphs[state.paragraphIndex];
    state.queue = paragraphIds(paragraph);
    state.draft = {};
    state.lastResult = null;
    state.screen = 'quiz';
    K.renderApp(true);
  };

  K.rereadDone = function () {
    K.state.draft = {};
    K.state.screen = 'quiz';
    K.renderApp(true);
  };

  K.retryFailed = function () {
    const state = K.state;
    const failed = state.lastResult ? state.lastResult.failed.slice() : [];
    if (!failed.length) return;
    state.queue = failed;
    state.draft = {};
    state.screen = 'reread';
    K.renderApp(true);
  };

  K.startFinalRound = function () {
    const state = K.state;
    state.stage = 'final';
    state.paragraphIndex = 0;
    state.queue = paragraphIds(K.paragraphs[0]);
    state.draft = {};
    state.lastResult = null;
    state.screen = 'quiz';
    K.renderApp(true);
  };

  K.advanceAfterParagraph = function () {
    const state = K.state;
    const last = state.paragraphIndex >= K.paragraphs.length - 1;

    if (state.stage === 'study') {
      if (!last) {
        state.paragraphIndex += 1;
        state.screen = 'read';
      } else {
        state.stage = 'final';
        state.paragraphIndex = 0;
        state.screen = 'finalIntro';
      }
      state.queue = [];
      state.draft = {};
      state.lastResult = null;
      K.renderApp(true);
      return;
    }

    if (!last) {
      state.paragraphIndex += 1;
      state.queue = paragraphIds(K.paragraphs[state.paragraphIndex]);
      state.draft = {};
      state.lastResult = null;
      state.screen = 'quiz';
      K.renderApp(true);
      return;
    }

    state.screen = 'finish';
    state.finishedAt = new Date().toISOString();
    state.queue = [];
    state.draft = {};
    state.lastResult = null;
    state.selectedAttempt = 1;
    K.renderApp(true);
  };

  /* ---------- Quiz progress and validation ---------- */
  K.missingQuestions = function () {
    const state = K.state;
    const missing = [];
    state.queue.forEach(function (blockId) {
      K.byId[blockId].block.questions.forEach(function (question) {
        if (state.draft[question.id] === undefined) missing.push(question);
      });
    });
    return missing;
  };

  K.updateQuizProgress = function () {
    const state = K.state;
    let total = 0;
    let unanswered = 0;
    state.queue.forEach(function (blockId) {
      K.byId[blockId].block.questions.forEach(function (question) {
        total += 1;
        if (state.draft[question.id] === undefined) unanswered += 1;
      });
    });
    const answered = total - unanswered;
    const countEl = document.getElementById('answered-count');
    const totalEl = document.getElementById('total-count');
    if (countEl) countEl.textContent = String(answered);
    if (totalEl) totalEl.textContent = String(total);
  };

  K.showQuizError = function (missing, shouldScroll) {
    missing.forEach(function (question) {
      const fieldset = document.querySelector('fieldset.question[data-q="' + question.id + '"]');
      if (fieldset) fieldset.classList.add('is-unanswered');
    });
    const errorNode = document.getElementById('quiz-error');
    if (errorNode) {
      const first = missing[0];
      const firstEntry = K.byId[first._blockId];
      errorNode.hidden = false;
      errorNode.textContent = 'Ответьте на все вопросы: осталось ' + missing.length + '. Первый пропуск — вопрос ' + first._num + ' абзаца ' + firstEntry.num + '.';
    }
    if (shouldScroll && missing.length) {
      const firstFieldset = document.querySelector('fieldset.question[data-q="' + missing[0].id + '"]');
      if (firstFieldset) {
        firstFieldset.scrollIntoView({ behavior: K.reducedMotion() ? 'auto' : 'smooth', block: 'center' });
        const radio = firstFieldset.querySelector('input[type="radio"]');
        if (radio) radio.focus({ preventScroll: true });
      }
    }
  };

  K.handleRadioChange = function (input) {
    const questionId = input.getAttribute('data-q');
    K.state.draft[questionId] = Number(input.value);
    K.saveState();
    K.updateQuizProgress();

    const fieldset = input.closest('fieldset.question');
    if (fieldset) fieldset.classList.remove('is-unanswered');

    const errorNode = document.getElementById('quiz-error');
    const missing = K.missingQuestions();
    if (errorNode && !errorNode.hidden) {
      if (!missing.length) errorNode.hidden = true;
      else K.showQuizError(missing, false);
    }
  };

  K.submitQuiz = function () {
    const state = K.state;
    if (state.screen !== 'quiz' || !state.queue.length) return;
    const missing = K.missingQuestions();
    if (missing.length) {
      K.showQuizError(missing, true);
      return;
    }

    const items = state.queue.map(function (blockId) {
      const block = K.byId[blockId].block;
      let correct = 0;
      block.questions.forEach(function (question) {
        const selected = Number(state.draft[question.id]);
        if (question.options[selected] && question.options[selected].correct) correct += 1;
      });
      const record = K.recordAttempt(blockId, correct, block.questions.length, state.stage);
      return {
        blockId: blockId,
        correct: correct,
        total: block.questions.length,
        pct: record.pct,
        attempt: record.attempt,
        passed: correct >= CFG.passCorrect
      };
    });

    state.lastResult = {
      stage: state.stage,
      paragraphIndex: state.paragraphIndex,
      items: items,
      failed: items.filter(function (item) { return !item.passed; }).map(function (item) { return item.blockId; })
    };
    state.queue = [];
    state.draft = {};
    state.screen = 'attemptResult';
    K.renderApp(true);
  };

  K.selectAttempt = function (attempt) {
    const stats = K.computeStats();
    const next = Math.max(1, Math.min(stats.maxAttempts, Number(attempt) || 1));
    K.state.selectedAttempt = next;
    K.renderApp(false);
    const tab = document.querySelector('[data-action="select-attempt"][data-attempt="' + next + '"]');
    if (tab) tab.focus({ preventScroll: true });
  };
})();
