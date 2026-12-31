(function () {
  'use strict';
  const K = window.SpektrApp;

  let modalType = null;
  let lastFocused = null;

  function modalHTML(type) {
    let eyebrow;
    let title;
    let body;
    let confirmLabel;
    let confirmAction;

    if (type === 'reset') {
      eyebrow = 'Сброс прогресса';
      title = 'Начать главу заново?';
      body = 'Весь прогресс, история попыток, карта результатов и график будут удалены. Это действие нельзя отменить.';
      confirmLabel = 'Начать заново';
      confirmAction = 'confirm-reset';
    } else {
      const info = K.getSurrenderInfo();
      eyebrow = 'Переход дальше';
      title = info.title;
      body = info.body;
      confirmLabel = info.confirmLabel;
      confirmAction = 'confirm-surrender';
    }

    return '<div class="modal-backdrop" data-action="backdrop-close">' +
      '<div class="modal" role="dialog" aria-modal="true" aria-labelledby="modal-title" aria-describedby="modal-body">' +
        '<button class="modal-close" type="button" data-action="close-modal" aria-label="Закрыть окно">×</button>' +
        '<p class="eyebrow">' + K.esc(eyebrow) + '</p>' +
        '<h2 id="modal-title">' + K.esc(title) + '</h2>' +
        '<p class="modal-body" id="modal-body">' + K.esc(body) + '</p>' +
        '<div class="modal-actions">' +
          '<button class="btn btn-secondary" type="button" data-action="close-modal" data-autofocus>' + (type === 'reset' ? 'Остаться' : 'Остаться и продолжить') + '</button>' +
          '<button class="btn btn-danger" type="button" data-action="' + confirmAction + '">' + K.esc(confirmLabel) + '</button>' +
        '</div>' +
      '</div>' +
    '</div>';
  }

  function openModal(type) {
    modalType = type;
    lastFocused = document.activeElement;
    const root = document.getElementById('modal-root');
    root.innerHTML = modalHTML(type);
    document.body.classList.add('modal-open');
    const autofocus = root.querySelector('[data-autofocus]');
    if (autofocus) autofocus.focus();
  }

  function closeModal(restoreFocus) {
    const root = document.getElementById('modal-root');
    if (root) root.innerHTML = '';
    document.body.classList.remove('modal-open');
    modalType = null;
    if (restoreFocus && lastFocused && document.contains(lastFocused)) {
      lastFocused.focus({ preventScroll: true });
    }
    lastFocused = null;
  }

  document.addEventListener('click', function (event) {
    const actionNode = event.target.closest('[data-action]');
    if (!actionNode) return;
    const action = actionNode.getAttribute('data-action');

    if (action === 'backdrop-close') {
      if (event.target === actionNode) closeModal(true);
      return;
    }

    switch (action) {
      case 'start':
        K.startNewChapter();
        break;
      case 'to-quiz':
        K.toQuizFromRead();
        break;
      case 'reread-done':
        K.rereadDone();
        break;
      case 'retry-failed':
        K.retryFailed();
        break;
      case 'advance':
        K.advanceAfterParagraph();
        break;
      case 'start-final':
        K.startFinalRound();
        break;
      case 'select-attempt':
        K.selectAttempt(actionNode.getAttribute('data-attempt'));
        break;
      case 'download-report':
        K.downloadReport();
        break;
      case 'ask-reset':
        openModal('reset');
        break;
      case 'ask-surrender':
        openModal('surrender');
        break;
      case 'close-modal':
        closeModal(true);
        break;
      case 'confirm-reset':
        closeModal(false);
        K.resetAll();
        break;
      case 'confirm-surrender':
        closeModal(false);
        K.advanceAfterParagraph();
        break;
      default:
        break;
    }
  });

  document.addEventListener('change', function (event) {
    const input = event.target.closest('input[type="radio"][data-q]');
    if (input) K.handleRadioChange(input);
  });

  document.addEventListener('submit', function (event) {
    if (event.target && event.target.id === 'quiz-form') {
      event.preventDefault();
      K.submitQuiz();
    }
  });

  document.addEventListener('keydown', function (event) {
    if (!modalType) return;
    const dialog = document.querySelector('#modal-root .modal');
    if (!dialog) return;

    if (event.key === 'Escape') {
      event.preventDefault();
      closeModal(true);
      return;
    }

    if (event.key === 'Tab') {
      const focusable = Array.prototype.slice.call(dialog.querySelectorAll('button:not([disabled]), [href], input:not([disabled]), [tabindex]:not([tabindex="-1"])'));
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey) {
        if (document.activeElement === first || !dialog.contains(document.activeElement)) {
          event.preventDefault();
          last.focus();
        }
      } else if (document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
  });

  function init() {
    K.loadState();
    K.renderApp(false);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
