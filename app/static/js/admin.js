(function () {
  'use strict';
  const App = window.App;
  const A = App.admin = {};
  const state = App.state;

  A.open = () => {
    state.adminTab = state.adminTab || 'users';
    state.adminData = null;
    state.adminFilters = state.adminFilters || { username: '', correct: '', usersOffset: 0, auditOffset: 0, resultsOffset: 0 };
    App.navigate('admin');
  };

  A.switchTab = (tab) => { state.adminTab = tab; state.adminData = null; App.navigate('admin'); };

  A.load = async () => {
    const tab = state.adminTab || 'users'; const f = state.adminFilters;
    try {
      const calls = [App.get('/admin/overview')];
      if (tab === 'users') calls.push(App.get(`/admin/users?limit=20&offset=${f.usersOffset}`));
      else if (tab === 'audit') {
        const params = new URLSearchParams({ limit: 20, offset: f.auditOffset });
        if (f.username) params.set('username', f.username);
        if (f.correct !== '') params.set('correct', f.correct);
        calls.push(App.get('/admin/audit-log?' + params.toString()));
      } else if (tab === 'results') calls.push(App.get(`/admin/results?limit=20&offset=${f.resultsOffset}`));
      else {
        calls.push(App.get('/admin/chapters?limit=50&offset=0'));
        if (state.selectedChapterId) calls.push(App.get(`/admin/chapters/${state.selectedChapterId}`).catch(() => null));
      }
      const results = await Promise.all(calls);
      const data = { overview: results[0], tab };
      if (tab === 'users') data.users = results[1];
      else if (tab === 'audit') data.audit = results[1];
      else if (tab === 'results') data.results = results[1];
      else {
        data.chapters = results[1];
        if (!state.selectedChapterId && results[1].items.length) {
          state.selectedChapterId = results[1].items[0].id;
          data.chapter = await App.get(`/admin/chapters/${state.selectedChapterId}`);
        } else { data.chapter = results[2] || null; if (!data.chapter) state.selectedChapterId = null; }
      }
      state.adminData = data; App.render(true);
    } catch (error) { App.toast(App.errorText(error)); }
  };
  App.after.admin = A.load;

  A.paint = () => App.render(true);
  A.reload = async () => { state.adminData = null; await A.load(); };
  A.openChapter = async (chapterId) => {
    state.selectedChapterId = Number(chapterId) || null;
    state.adminData = null;
    await A.load();
  };

  function pager(total, offset, tab) {
    if (total <= 20) return '';
    const from = offset + 1; const to = Math.min(total, offset + 20);
    return `<div class="pager"><span>Показано ${from}–${to} из ${total}</span><div class="pager-controls"><button class="btn btn-ghost btn-sm" type="button" data-action="admin-page" data-tab="${tab}" data-offset="${Math.max(0, offset - 20)}"${offset <= 0 ? ' disabled' : ''}>← Назад</button><button class="btn btn-ghost btn-sm" type="button" data-action="admin-page" data-tab="${tab}" data-offset="${offset + 20}"${offset + 20 >= total ? ' disabled' : ''}>Вперёд →</button></div></div>`;
  }

  function usersTab(data) {
    const rows = data.users.items.map((u) => `<tr><td><strong>${App.esc(u.login)}</strong></td><td>${App.esc(u.group_number)}</td><td class="num">${u.list_number}</td><td><span class="badge ${u.role === 'admin' ? 'badge-violet' : ''}">${u.role === 'admin' ? 'администратор' : 'студент'}</span></td><td><span class="badge ${u.is_active ? 'badge-ok' : 'badge-bad'}">${u.is_active ? 'активен' : 'отключён'}</span></td><td>${App.fmtDate(u.created_at)}</td><td><div class="action-row"><button class="btn btn-ghost btn-sm" type="button" data-action="admin-user-role" data-id="${u.id}">${u.role === 'admin' ? 'Сделать студентом' : 'Сделать админом'}</button><button class="btn btn-ghost btn-sm" type="button" data-action="admin-user-active" data-id="${u.id}">${u.is_active ? 'Отключить' : 'Включить'}</button><button class="btn btn-danger-soft btn-sm" type="button" data-action="admin-user-delete" data-id="${u.id}" data-login="${App.esc(u.login)}">Удалить</button></div></td></tr>`).join('');
    return '<section class="admin-card"><h2>Пользователи</h2><form id="admin-user-form" class="inline-form" style="margin-bottom:16px"><div class="field"><label>Номер группы</label><input name="group_number" required maxlength="20" placeholder="ИУ7-21Б"></div><div class="field"><label>Номер в списке</label><input name="list_number" type="number" min="1" max="200" required placeholder="12"></div><div class="field"><label>Пароль</label><input name="password" type="password" minlength="8" required placeholder="Не менее 8 символов"></div><div class="field"><label>Роль</label><select name="role"><option value="student">Студент</option><option value="admin">Администратор</option></select></div><button class="btn btn-primary" type="submit">Добавить</button></form><div class="table-scroll"><table class="data-table"><thead><tr><th>Логин</th><th>Группа</th><th>№</th><th>Роль</th><th>Статус</th><th>Создан</th><th>Действия</th></tr></thead><tbody>' + rows + '</tbody></table></div>' + pager(data.users.total, data.users.offset, 'users') + '<p class="soft-note">Пароли хранятся только как хеши Argon2id. Логин создаётся из номера группы и номера в списке.</p></section>';
  }

  function auditTab(data) {
    const f = state.adminFilters;
    const rows = data.audit.items.map((e) => `<tr><td>${App.fmtDate(e.ts)}</td><td><strong>${App.esc(e.username || '—')}</strong></td><td>${App.esc(e.question)}</td><td>${e.answer ? App.esc(e.answer) : '<span class="badge">нет ответа</span>'}</td><td><span class="badge ${e.correct ? 'badge-ok' : 'badge-bad'}">${e.correct ? 'правильный' : 'неправильный'}</span></td></tr>`).join('');
    return '<section class="admin-card"><h2>Журнал ответов</h2>' +
      `<form id="admin-audit-form" class="inline-form" style="margin-bottom:16px"><div class="field"><label>Имя пользователя (логин)</label><input name="username" maxlength="80" value="${App.esc(f.username)}" placeholder="ИУ7-21Б-12"></div><div class="field"><label>Ответ</label><select name="correct"><option value=""${f.correct === '' ? ' selected' : ''}>Все</option><option value="true"${f.correct === 'true' ? ' selected' : ''}>Правильные</option><option value="false"${f.correct === 'false' ? ' selected' : ''}>Неправильные</option></select></div><button class="btn btn-primary" type="submit">Показать</button></form>` +
      (rows ? '<div class="table-scroll"><table class="data-table"><thead><tr><th>Время</th><th>Пользователь</th><th>Вопрос</th><th>Ответ</th><th>Отметка</th></tr></thead><tbody>' + rows + '</tbody></table></div>' : '<div class="empty-note">Записей журнала пока нет. Журнал пополняется после каждой отправки ответов.</div>') +
      pager(data.audit.total, data.audit.offset, 'audit') + '<p class="soft-note">Файл журнала: logs/answers.log (JSON Lines). Каждая запись содержит пользователя, вопрос, выбранный ответ и отметку правильности.</p></section>';
  }

  function resultsTab(data) {
    const rows = data.results.items.map((r) => `<tr><td><strong>${App.esc(r.username || '—')}</strong></td><td>${App.esc(r.chapter_title || '—')}</td><td class="num"><span class="badge ${r.final_passed ? 'badge-ok' : 'badge-bad'}">${r.final_correct} / ${r.final_total} · ${r.final_percent}%</span>${r.timed_out ? ' <span class="badge">таймер</span>' : ''}</td><td class="num">${r.total_attempts}</td><td class="num">${r.pearson_r_display}</td><td>${App.fmtDate(r.completed_at)}</td><td><button class="btn btn-secondary btn-sm" type="button" data-action="open-report" data-run="${r.id}">Отчёт</button></td></tr>`).join('');
    return '<section class="admin-card"><h2>Результаты тестирования</h2>' + (rows ? '<div class="table-scroll"><table class="data-table"><thead><tr><th>Студент</th><th>Глава</th><th>Выходной тест</th><th>Попыток</th><th>Корреляция</th><th>Завершено</th><th></th></tr></thead><tbody>' + rows + '</tbody></table></div>' : '<div class="empty-note">Завершённых попыток пока нет.</div>') + pager(data.results.total, data.results.offset, 'results') + '<p class="soft-note">Коэффициент корреляции и итоговые показатели рассчитываются на сервере модулем analytics.</p></section>';
  }

  function contentTab(data) {
    const chapters = data.chapters.items;
    const options = chapters.map((c) => `<option value="${c.id}"${c.id === state.selectedChapterId ? ' selected' : ''}>${App.esc(c.title)}${c.is_published ? '' : ' (черновик)'}</option>`).join('');
    const toolbar = `<div class="admin-toolbar"><div class="field" style="flex:1 1 260px;margin:0"><label>Глава</label><select id="admin-chapter-select">${options || '<option value="">Нет глав</option>'}</select></div><div class="action-row"><button class="btn btn-primary btn-sm" type="button" data-action="admin-chapter-new">Новая глава</button>${data.chapter ? '<button class="btn btn-ghost btn-sm" type="button" data-action="admin-chapter-edit">Изменить главу</button><button class="btn btn-danger-soft btn-sm" type="button" data-action="admin-chapter-delete">Удалить главу</button>' : ''}</div></div>`;
    if (!data.chapter) return '<section class="admin-card"><h2>Текст, вопросы и ключи</h2>' + toolbar + '<div class="empty-note">В базе пока нет глав. Создайте главу, добавьте параграфы, абзацы с текстом и вопросы с верными вариантами — ключи будут сохранены в виде HMAC-хешей.</div></section>';
    const chapter = data.chapter;
    const blocksHtml = chapter.paragraphs.map((p) => {
      const blocks = p.blocks.map((b) => {
        const questions = b.questions.map((q) => `<div class="question-admin"><div class="question-admin-top"><div><strong>${App.esc(q.prompt)}</strong><small>${q.kind === 'regular' ? 'обычный · позиция ' + q.position : 'замена' } · уровень ${q.level} (${App.esc(q.level_label)})${q.replaces_question_id ? ' · заменяет вопрос #' + q.replaces_question_id : ''}</small></div><div class="action-row">${q.exit_candidate ? '<span class="badge badge-violet">выходной</span>' : ''}<span class="badge ${q.has_key ? 'badge-ok' : 'badge-bad'}">${q.has_key ? 'ключ: хеш' : 'нет ключа'}</span><button class="btn btn-ghost btn-sm" type="button" data-action="question-edit" data-id="${q.id}" data-block="${b.id}">Изменить</button><button class="btn btn-danger-soft btn-sm" type="button" data-action="question-delete" data-id="${q.id}" data-prompt="${App.esc(q.prompt.slice(0, 80))}">Удалить</button></div></div><ul class="q-options-list">${q.options.map((o) => `<li>${o.position}. ${App.esc(o.text)}</li>`).join('')}</ul></div>`).join('');
        return `<div class="content-block"><div class="content-block-head"><div><strong>${b.num}. ${App.esc(b.title)}</strong><small>${App.esc(b.kicker)} · сложность ${b.complexity_bars}/5 · вопросов: ${b.questions.length}</small></div><div class="action-row"><button class="btn btn-ghost btn-sm" type="button" data-action="block-edit" data-id="${b.id}" data-paragraph="${p.id}">Изменить текст</button><button class="btn btn-primary btn-sm" type="button" data-action="question-new" data-block="${b.id}">Добавить вопрос</button><button class="btn btn-danger-soft btn-sm" type="button" data-action="block-delete" data-id="${b.id}">Удалить</button></div></div><p>${App.esc(b.text.length > 230 ? b.text.slice(0, 230) + '…' : b.text)}</p><div class="question-admin-list">${questions || '<div class="field-hint">Вопросов пока нет.</div>'}</div></div>`;
      }).join('');
      return `<div class="content-paragraph"><h3><span>§ ${p.num} · ${App.esc(p.title)}</span><span class="action-row"><button class="btn btn-primary btn-sm" type="button" data-action="block-new" data-paragraph="${p.id}">Добавить абзац</button><button class="btn btn-ghost btn-sm" type="button" data-action="paragraph-edit" data-id="${p.id}">Изменить параграф</button><button class="btn btn-danger-soft btn-sm" type="button" data-action="paragraph-delete" data-id="${p.id}">Удалить</button></span></h3><p class="field-hint" style="margin:0 0 6px">${App.esc(p.lead)}</p>${blocks || '<div class="field-hint">Абзацев пока нет.</div>'}</div>`;
    }).join('');
    return `<section class="admin-card"><h2>Текст, вопросы и ключи</h2>${toolbar}<div class="admin-toolbar"><div class="field-hint">Slug: <strong>${App.esc(chapter.slug)}</strong> · выходной тест: ${Math.round(chapter.final_time_seconds / 60)} мин · ${chapter.paragraphs.length} параграфа · ${chapter.paragraphs.reduce((n, p) => n + p.blocks.length, 0)} абзацев</div><button class="btn btn-primary btn-sm" type="button" data-action="paragraph-new" data-chapter="${chapter.id}">Добавить параграф</button></div><div class="content-tree">${blocksHtml || '<div class="empty-note">В главе пока нет параграфов. Добавьте первый параграф, затем абзацы с текстом и вопросы.</div>'}</div><p class="soft-note">Ключи правильных ответов в базе не хранятся в открытом виде: сохраняется только HMAC-SHA-256 (answer_keys.key_hash). При изменении вопроса верный вариант нужно выбрать заново.</p></section>`;
  }

  App.views.admin = function () {
    if (App.me.role !== 'admin') return '<section class="view"><div class="empty-note">Недостаточно прав.</div></section>';
    const tabs = [['users', 'Пользователи'], ['content', 'Контент и вопросы'], ['audit', 'Журнал ответов'], ['results', 'Результаты']];
    const active = state.adminTab || 'users';
    let inner = '<div class="empty-note">Загружаем данные панели управления…</div>';
    if (state.adminData) {
      inner = active === 'users' ? usersTab(state.adminData) : active === 'audit' ? auditTab(state.adminData) : active === 'results' ? resultsTab(state.adminData) : contentTab(state.adminData);
    }
    const ov = state.adminData ? state.adminData.overview : null;
    const kpis = ov ? `<div class="kpi-row"><article class="kpi-card"><p class="kpi-label">Пользователи</p><p class="kpi-value">${ov.users}</p><p class="kpi-note">студентов: ${ov.students}</p></article><article class="kpi-card"><p class="kpi-label">Главы</p><p class="kpi-value">${ov.chapters}</p><p class="kpi-note">учебных материалов в базе</p></article><article class="kpi-card"><p class="kpi-label">Завершено попыток</p><p class="kpi-value">${ov.completed_runs}</p><p class="kpi-note">активных сейчас: ${ov.active_runs}</p></article><article class="kpi-card"><p class="kpi-label">Аудит</p><p class="kpi-value">JSONL</p><p class="kpi-note">все ответы пользователей пишутся в logs/answers.log</p></article></div>` : '';
    return '<section class="view admin-shell"><div class="admin-head"><div><p class="eyebrow">Панель управления</p><h1>Администрирование</h1></div><div class="admin-tabs" role="tablist">' + tabs.map(([key, label]) => `<button class="admin-tab${active === key ? ' is-active' : ''}" type="button" role="tab" aria-selected="${active === key}" data-action="admin-tab" data-tab="${key}">${label}</button>`).join('') + '</div></div>' + kpis + inner + '</section>';
  };

  function modalForm(title, bodyHTML, submitLabel, handler) {
    App.modalForm = handler;
    App.openModal('<button class="modal-close" type="button" data-action="close-modal" aria-label="Закрыть окно">×</button><p class="eyebrow">Редактор</p><h2>' + App.esc(title) + '</h2><form id="modal-form" novalidate>' + bodyHTML + '<p id="modal-error" class="form-message" hidden></p><div class="modal-actions"><button class="btn btn-secondary" type="button" data-action="close-modal">Отмена</button><button class="btn btn-primary" type="submit">' + App.esc(submitLabel) + '</button></div></form>', true);
  }
  A.modalForm = modalForm;

  function field(label, name, value, opts) {
    const o = opts || {};
    return `<div class="field${o.wide ? ' is-wide' : ''}"><label>${label}</label><input name="${name}" value="${App.esc(value == null ? '' : value)}"${o.type ? ` type="${o.type}"` : ''}${o.required ? ' required' : ''}${o.min != null ? ` min="${o.min}"` : ''}${o.max != null ? ` max="${o.max}"` : ''}></div>`;
  }
  function textArea(label, name, value, wide) {
    return `<div class="field${wide === false ? '' : ' is-wide'}"><label>${label}</label><textarea name="${name}" required>${App.esc(value || '')}</textarea></div>`;
  }

  A.createUser = async (form) => {
    const fd = new FormData(form);
    try {
      await App.post('/admin/users', { group_number: fd.get('group_number'), list_number: Number(fd.get('list_number')), password: fd.get('password'), role: fd.get('role') });
      App.toast('Пользователь создан'); form.reset(); await A.reload();
    } catch (error) { App.toast(App.errorText(error)); }
  };
  A.findUser = (id) => state.adminData.users.items.find((u) => u.id === Number(id));
  A.toggleUserRole = async (id) => { const u = A.findUser(id); if (!u) return; try { await App.patch(`/admin/users/${id}`, { role: u.role === 'admin' ? 'student' : 'admin' }); App.toast('Роль изменена'); await A.reload(); } catch (error) { App.toast(App.errorText(error)); } };
  A.toggleUserActive = async (id) => { const u = A.findUser(id); if (!u) return; try { await App.patch(`/admin/users/${id}`, { is_active: !u.is_active }); App.toast('Статус изменён'); await A.reload(); } catch (error) { App.toast(App.errorText(error)); } };
  A.deleteConfirmed = async (payload) => {
    try {
      if (payload.kind === 'user') await App.del(`/admin/users/${payload.id}`);
      else if (payload.kind === 'chapter') { await App.del(`/admin/chapters/${payload.id}`); state.selectedChapterId = null; }
      else if (payload.kind === 'paragraph') await App.del(`/admin/paragraphs/${payload.id}`);
      else if (payload.kind === 'block') await App.del(`/admin/blocks/${payload.id}`);
      else if (payload.kind === 'question') await App.del(`/admin/questions/${payload.id}`);
      App.toast('Удалено'); await A.reload();
    } catch (error) { App.toast(App.errorText(error)); }
  };

  A.applyAudit = async (form) => {
    const fd = new FormData(form);
    state.adminFilters.username = String(fd.get('username') || '').trim();
    state.adminFilters.correct = String(fd.get('correct') || '');
    state.adminFilters.auditOffset = 0; await A.reload();
  };
  A.page = async (tab, offset) => {
    if (tab === 'users') state.adminFilters.usersOffset = Math.max(0, offset);
    else if (tab === 'audit') state.adminFilters.auditOffset = Math.max(0, offset);
    else if (tab === 'results') state.adminFilters.resultsOffset = Math.max(0, offset);
    await A.reload();
  };

  A.newChapter = () => {
    modalForm('Новая глава',
      '<div class="form-grid">' + field('Slug (латиница, дефис)', 'slug', '', { required: true }) + field('Время выходного теста, сек', 'final_time_seconds', 900, { type: 'number', required: true, min: 60 }) + field('Заголовок', 'title', '', { required: true, wide: true }) + textArea('Описание', 'description', '') + '</div><label class="inline-check"><input type="checkbox" name="is_published" checked> Опубликовать для студентов</label>',
      'Создать главу', async (fd) => {
        const chapter = await App.post('/admin/chapters', { slug: fd.get('slug'), title: fd.get('title'), description: fd.get('description'), final_time_seconds: Number(fd.get('final_time_seconds')), is_published: fd.get('is_published') === 'on' });
        state.selectedChapterId = chapter.id; App.closeModal(); App.toast('Глава создана'); await A.reload();
      });
  };
  A.editChapter = () => {
    const c = state.adminData.chapter;
    modalForm('Изменить главу',
      '<div class="form-grid">' + field('Slug', 'slug', c.slug, { required: true }) + field('Время выходного теста, сек', 'final_time_seconds', c.final_time_seconds, { type: 'number', required: true, min: 60 }) + field('Заголовок', 'title', c.title, { required: true, wide: true }) + textArea('Описание', 'description', c.description) + '</div><label class="inline-check"><input type="checkbox" name="is_published"' + (c.is_published ? ' checked' : '') + '> Опубликовать для студентов</label>',
      'Сохранить', async (fd) => {
        await App.put(`/admin/chapters/${c.id}`, { slug: fd.get('slug'), title: fd.get('title'), description: fd.get('description'), is_published: fd.get('is_published') === 'on', final_time_seconds: Number(fd.get('final_time_seconds')) });
        App.closeModal(); App.toast('Глава обновлена'); await A.reload();
      });
  };
  A.newParagraph = () => {
    const chapter = state.adminData.chapter;
    modalForm('Новый параграф',
      '<div class="form-grid">' + field('Номер (пусто — следующий)', 'num', '', { type: 'number', min: 1 }) + field('Заголовок', 'title', '', { required: true }) + textArea('Лид параграфа', 'lead', '') + '</div>',
      'Добавить', async (fd) => {
        const body = { title: fd.get('title'), lead: fd.get('lead') }; if (fd.get('num')) body.num = Number(fd.get('num'));
        await App.post(`/admin/chapters/${chapter.id}/paragraphs`, body); App.closeModal(); App.toast('Параграф добавлен'); await A.reload();
      });
  };
  A.editParagraph = (id) => {
    const p = state.adminData.chapter.paragraphs.find((item) => item.id === Number(id)); if (!p) return;
    modalForm('Изменить параграф', '<div class="form-grid">' + field('Номер', 'num', p.num, { type: 'number', required: true, min: 1 }) + field('Заголовок', 'title', p.title, { required: true }) + textArea('Лид параграфа', 'lead', p.lead) + '</div>', 'Сохранить', async (fd) => {
      await App.put(`/admin/paragraphs/${p.id}`, { num: Number(fd.get('num')), title: fd.get('title'), lead: fd.get('lead') }); App.closeModal(); await A.reload();
    });
  };
  A.newBlock = (paragraphId) => {
    modalForm('Новый абзац с текстом', '<div class="form-grid">' + field('Номер (пусто — следующий)', 'num', '', { type: 'number', min: 1 }) + field('Метка (Основа / Углубление / Тонкости)', 'kicker', 'Основа', { required: true }) + field('Сложность, полос 1–5', 'complexity_bars', 1, { type: 'number', required: true, min: 1, max: 5 }) + field('Название абзаца', 'title', '', { required: true, wide: true }) + textArea('Текст абзаца', 'text', '') + '</div>', 'Добавить', async (fd) => {
      const body = { title: fd.get('title'), text: fd.get('text'), kicker: fd.get('kicker'), complexity_bars: Number(fd.get('complexity_bars')) }; if (fd.get('num')) body.num = Number(fd.get('num'));
      await App.post(`/admin/paragraphs/${paragraphId}/blocks`, body); App.closeModal(); await A.reload();
    });
  };
  A.editBlock = (paragraphId, blockId) => {
    const p = state.adminData.chapter.paragraphs.find((item) => item.id === Number(paragraphId)); const b = p && p.blocks.find((x) => x.id === Number(blockId)); if (!b) return;
    modalForm('Изменить абзац', '<div class="form-grid">' + field('Номер', 'num', b.num, { type: 'number', required: true, min: 1 }) + field('Метка', 'kicker', b.kicker, { required: true }) + field('Сложность, полос 1–5', 'complexity_bars', b.complexity_bars, { type: 'number', required: true, min: 1, max: 5 }) + field('Название абзаца', 'title', b.title, { required: true, wide: true }) + textArea('Текст абзаца', 'text', b.text) + '</div>', 'Сохранить', async (fd) => {
      await App.put(`/admin/blocks/${b.id}`, { num: Number(fd.get('num')), kicker: fd.get('kicker'), complexity_bars: Number(fd.get('complexity_bars')), title: fd.get('title'), text: fd.get('text') }); App.closeModal(); await A.reload();
    });
  };
  A.newQuestion = (blockId) => {
    const block = state.adminData.chapter.paragraphs.flatMap((p) => p.blocks).find((b) => b.id === Number(blockId)); if (!block) return;
    const candidates = block.questions.filter((q) => q.kind === 'regular' && q.exit_candidate);
    const candidateOptions = '<option value="">— выберите исходный выходной вопрос —</option>' + candidates.map((q) => `<option value="${q.id}">Позиция ${q.position}: ${App.esc(q.prompt.slice(0, 60))}</option>`).join('');
    modalForm('Новый вопрос · ' + block.title,
      '<div class="field is-wide"><label>Текст вопроса</label><textarea name="prompt" required></textarea></div>' +
      '<div class="form-grid">' + [1, 2, 3, 4].map((i) => field('Вариант ' + i, 'option' + i, '', { required: true })).join('') + '</div>' +
      '<div class="form-grid"><div class="field"><label>Верный вариант (ключ будет захеширован)</label><select name="correct_index" required><option value="">Выберите верный вариант</option><option value="0">Вариант 1</option><option value="1">Вариант 2</option><option value="2">Вариант 3</option><option value="3">Вариант 4</option></select></div>' +
      '<div class="field"><label>Уровень сложности</label><select name="level"><option value="1">1 · Узнавание</option><option value="2">2 · Понимание</option><option value="3">3 · Применение</option><option value="4">4 · Анализ</option></select></div>' +
      '<div class="field"><label>Тип вопроса</label><select name="kind"><option value="regular">Обычный</option><option value="replacement">Замена для выходного</option></select></div>' +
      '<div class="field"><label>Исходный выходной вопрос (для замены)</label><select name="replaces_question_id">' + candidateOptions + '</select><span class="field-hint">Замены создаются для обычных вопросов на позициях 2 и 4.</span></div></div>',
      'Добавить вопрос', async (fd) => {
        const options = [1, 2, 3, 4].map((i) => ({ text: String(fd.get('option' + i) || '').trim() }));
        const body = { prompt: String(fd.get('prompt') || '').trim(), options, correct_index: Number(fd.get('correct_index')), level: Number(fd.get('level')), kind: fd.get('kind') };
        if (body.kind === 'replacement') { if (!fd.get('replaces_question_id')) throw new Error('Для замены выберите исходный выходной вопрос'); body.replaces_question_id = Number(fd.get('replaces_question_id')); }
        await App.post(`/admin/blocks/${block.id}/questions`, body); App.closeModal(); App.toast('Вопрос добавлен, ключ сохранён как хеш'); await A.reload();
      });
  };
  A.editQuestion = (blockId, questionId) => {
    const block = state.adminData.chapter.paragraphs.flatMap((p) => p.blocks).find((b) => b.id === Number(blockId)); const q = block && block.questions.find((x) => x.id === Number(questionId)); if (!q) return;
    const opts = [1, 2, 3, 4].map((pos) => (q.options.find((o) => o.position === pos) || {}).text || '');
    modalForm((q.kind === 'replacement' ? 'Изменить замену' : 'Изменить вопрос') + ' #' + q.id,
      '<p class="field-hint" style="margin:0 0 10px">Ключ хранится только как хеш, поэтому выберите верный вариант заново. После сохранения ключ будет пересчитан.</p>' +
      '<div class="field is-wide"><label>Текст вопроса</label><textarea name="prompt" required>' + App.esc(q.prompt) + '</textarea></div>' +
      '<div class="form-grid">' + [1, 2, 3, 4].map((i) => field('Вариант ' + i, 'option' + i, opts[i - 1], { required: true })).join('') + '</div>' +
      '<div class="form-grid"><div class="field"><label>Верный вариант</label><select name="correct_index" required><option value="">Выберите верный вариант</option><option value="0">Вариант 1</option><option value="1">Вариант 2</option><option value="2">Вариант 3</option><option value="3">Вариант 4</option></select></div>' +
      '<div class="field"><label>Уровень сложности</label><select name="level">' + ['1 · Узнавание', '2 · Понимание', '3 · Применение', '4 · Анализ'].map((l, i) => `<option value="${i + 1}"${q.level === i + 1 ? ' selected' : ''}>${l}</option>`).join('') + '</select></div></div>',
      'Сохранить и пересчитать ключ', async (fd) => {
        const options = [1, 2, 3, 4].map((i) => ({ text: String(fd.get('option' + i) || '').trim() }));
        await App.put(`/admin/questions/${q.id}`, { prompt: String(fd.get('prompt') || '').trim(), options, correct_index: Number(fd.get('correct_index')), level: Number(fd.get('level')) });
        App.closeModal(); App.toast('Вопрос обновлён'); await A.reload();
      });
  };
})();
