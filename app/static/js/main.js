(function () {
  'use strict';
  const App = window.App;
  const state = App.state;

  function paintCurrent() {
    document.getElementById('app').innerHTML = App.views[App.view](App.params);
    App.renderHeader();
  }

  async function boot() {
    try {
      App.me = await App.get('/auth/me', { skipAuthRedirect: true });
      App.student.goDashboard();
    } catch (error) {
      App.me = null;
      App.navigate('auth', { mode: 'login' });
    }
  }

  async function logout() {
    try { await App.post('/auth/logout', undefined, { skipAuthRedirect: true }); } catch (error) { /* сессия уже закрыта */ }
    App.stopTimer(); App.me = null;
    Object.keys(state).forEach((key) => { delete state[key]; });
    App.navigate('auth', { mode: 'login' });
  }

  function showAuthMessage(message, ok) {
    const node = document.getElementById('auth-message'); if (!node) return;
    node.hidden = !message; node.textContent = message || ''; node.classList.toggle('is-ok', !!ok);
  }

  async function submitAuth(form, mode) {
    const fd = new FormData(form); const message = document.getElementById('auth-message');
    if (message) message.hidden = true;
    const listNumber = Number(fd.get('list_number'));
    if (!fd.get('group_number') || !listNumber || listNumber < 1) { showAuthMessage('Укажите номер группы и номер в списке (от 1).'); return; }
    if (String(fd.get('password') || '').length < (mode === 'register' ? 8 : 1)) { showAuthMessage(mode === 'register' ? 'Пароль должен содержать не менее 8 символов.' : 'Введите пароль.'); return; }
    const button = form.querySelector('button[type="submit"]'); if (button) button.disabled = true;
    try {
      const payload = { group_number: fd.get('group_number'), list_number: listNumber, password: fd.get('password') };
      const result = await App.post(mode === 'register' ? '/auth/register' : '/auth/login', payload, { skipAuthRedirect: true });
      App.me = result.user;
      state.dashboard = null;
      App.student.goDashboard();
    } catch (error) {
      showAuthMessage(App.errorText(error));
    } finally { if (button) button.disabled = false; }
  }

  const clickActions = {
    'auth-mode': (node) => App.navigate('auth', { mode: node.getAttribute('data-mode') }),
    'logout': () => logout(),
    'go-dashboard': () => App.student.goDashboard(),
    'open-admin': () => App.admin.open(),
    'start-chapter': (node) => App.student.startChapter(Number(node.getAttribute('data-chapter'))),
    'resume-run': (node) => App.student.openRun(Number(node.getAttribute('data-run'))),
    'open-report': (node) => { state.report = null; App.navigate('finish', { runId: Number(node.getAttribute('data-run')) }); },
    'to-quiz': () => App.student.startParagraph(),
    'reread-done': () => App.student.startParagraph(),
    'retry-failed': () => App.student.retryFailed(),
    'advance': () => App.student.advance(),
    'ask-surrender': () => App.confirm({
      title: 'Сдаться и перейти дальше?',
      body: 'Непройденные абзацы останутся без зачёта. Если вы уже дошли до последнего параграфа, откроется выходной тест; эти темы встретятся там снова.',
      confirmLabel: 'Сдаться и перейти',
      action: 'surrender'
    }),
    'start-final': () => App.student.startFinal(),
    'select-attempt': (node) => App.student.selectAttempt(Number(node.getAttribute('data-k'))),
    'download-report': () => App.student.downloadReport(),
    'restart-chapter': () => App.confirm({
      title: 'Пройти главу заново?',
      body: 'Текущий отчёт останется в истории результатов. Начнётся новая попытка главы с чистого листа: параграфы, выходной тест и таймер.',
      confirmLabel: 'Начать заново',
      danger: false,
      action: 'restart-chapter-confirm'
    }),
    'admin-tab': (node) => App.admin.switchTab(node.getAttribute('data-tab')),
    'admin-page': (node) => App.admin.page(node.getAttribute('data-tab'), Number(node.getAttribute('data-offset'))),
    'admin-queue-process': () => App.admin.processQueue(),
    'admin-queue-retry': () => App.admin.retryFailed(),
    'admin-user-role': (node) => App.admin.toggleUserRole(Number(node.getAttribute('data-id'))),
    'admin-user-active': (node) => App.admin.toggleUserActive(Number(node.getAttribute('data-id'))),
    'admin-user-delete': (node) => App.confirm({
      title: 'Удалить пользователя?',
      body: 'Учётная запись ' + node.getAttribute('data-login') + ' и все её попытки и ответы будут удалены. Журнал в файле сохранится.',
      confirmLabel: 'Удалить пользователя',
      action: 'admin-delete-confirm',
      payload: { kind: 'user', id: Number(node.getAttribute('data-id')) }
    }),
    'admin-chapter-new': () => App.admin.newChapter(),
    'admin-chapter-edit': () => App.admin.editChapter(),
    'admin-chapter-delete': () => App.confirm({
      title: 'Удалить главу?',
      body: 'Если по главе уже есть попытки или результаты, сервер запретит удаление. Действие нельзя отменить.',
      confirmLabel: 'Удалить главу',
      action: 'admin-delete-confirm',
      payload: { kind: 'chapter', id: state.adminData.chapter.id }
    }),
    'paragraph-new': () => App.admin.newParagraph(),
    'paragraph-edit': (node) => App.admin.editParagraph(Number(node.getAttribute('data-id'))),
    'paragraph-delete': (node) => App.confirm({
      title: 'Удалить параграф?', body: 'Параграф и все его абзацы и вопросы будут удалены, если по ним ещё нет результатов.',
      confirmLabel: 'Удалить параграф', action: 'admin-delete-confirm',
      payload: { kind: 'paragraph', id: Number(node.getAttribute('data-id')) }
    }),
    'block-new': (node) => App.admin.newBlock(Number(node.getAttribute('data-paragraph'))),
    'block-edit': (node) => App.admin.editBlock(Number(node.getAttribute('data-paragraph')), Number(node.getAttribute('data-id'))),
    'block-delete': (node) => App.confirm({
      title: 'Удалить абзац?', body: 'Текст абзаца, его вопросы и захешированные ключи будут удалены, если абзац ещё не использовался в попытках.',
      confirmLabel: 'Удалить абзац', action: 'admin-delete-confirm',
      payload: { kind: 'block', id: Number(node.getAttribute('data-id')) }
    }),
    'question-new': (node) => App.admin.newQuestion(Number(node.getAttribute('data-block'))),
    'question-edit': (node) => App.admin.editQuestion(Number(node.getAttribute('data-block')), Number(node.getAttribute('data-id'))),
    'question-delete': (node) => App.confirm({
      title: 'Удалить вопрос?', body: 'Вопрос: «' + node.getAttribute('data-prompt') + '…». Если он уже использовался в попытках или входит в выходной тест, сервер запретит удаление.',
      confirmLabel: 'Удалить вопрос', action: 'admin-delete-confirm',
      payload: { kind: 'question', id: Number(node.getAttribute('data-id')) }
    })
  };

  document.addEventListener('click', async (event) => {
    const node = event.target.closest('[data-action]');
    if (!node) return;
    const action = node.getAttribute('data-action');

    if (action === 'backdrop-close') { if (event.target === node) App.closeModal(); return; }
    if (action === 'close-modal') { App.closeModal(); return; }
    if (action === 'modal-submit-confirm') {
      const sub = App.modalSubmit; App.closeModal(); if (sub && sub.resolve) sub.resolve(true); return;
    }
    if (action === 'modal-confirm') {
      const conf = App.modalConfirm; App.closeModal(); if (!conf) return;
      if (conf.action === 'surrender') { App.student.surrenderConfirmed(); return; }
      if (conf.action === 'restart-chapter-confirm') { App.student.restartConfirmed(); return; }
      if (conf.action === 'admin-delete-confirm') { App.admin.deleteConfirmed(conf.payload); return; }
    }
    const handler = clickActions[action];
    if (handler) { event.preventDefault(); try { await handler(node); } catch (error) { App.toast(App.errorText(error)); } }
  });

  document.addEventListener('submit', async (event) => {
    const form = event.target;
    if (!form || !form.id) return;
    const id = form.id;
    if (id === 'login-form' || id === 'register-form') { event.preventDefault(); await submitAuth(form, id === 'register-form' ? 'register' : 'login'); return; }
    if (id === 'quiz-form') { event.preventDefault(); await App.student.submitQuiz(); return; }
    if (id === 'final-form') { event.preventDefault(); await App.student.submitFinal(false); return; }
    if (id === 'admin-user-form') { event.preventDefault(); await App.admin.createUser(form); return; }
    if (id === 'admin-audit-form') { event.preventDefault(); await App.admin.applyAudit(form); return; }
    if (id === 'modal-form') {
      event.preventDefault();
      if (!App.modalForm) return;
      const button = form.querySelector('button[type="submit"]'); if (button) button.disabled = true;
      App.modalError('');
      try { await App.modalForm(new FormData(form), form); }
      catch (error) {
        if (error && error.status === 401) return;
        const message = error && error.status === 422 && Array.isArray(error.data && error.data.detail)
          ? error.data.detail.map((item) => item.message).join('; ') : App.errorText(error);
        App.modalError(message);
      } finally { if (button) button.disabled = false; }
    }
  });

  document.addEventListener('change', (event) => {
    const input = event.target;
    if (input.matches('input[type="radio"][data-qid]')) { App.student.answerChanged(input); return; }
    if (input.id === 'admin-chapter-select') { App.admin.openChapter(input.value); }
  });

  document.addEventListener('keydown', (event) => {
    const root = document.getElementById('modal-root'); if (!root || !root.firstChild) return;
    if (event.key === 'Escape') { event.preventDefault(); App.closeModal(); return; }
    if (event.key === 'Tab') {
      const dialog = root.querySelector('.modal'); if (!dialog) return;
      const items = Array.from(dialog.querySelectorAll('button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])')).filter((el) => el.offsetParent !== null);
      if (!items.length) return;
      const first = items[0]; const last = items[items.length - 1];
      if (event.shiftKey && (document.activeElement === first || !dialog.contains(document.activeElement))) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    }
  });

  let resizeTimer = null;
  window.addEventListener('resize', () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => { if (App.view === 'finish' && state.report) App.student.drawFinishChart(); }, 120);
  });

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
