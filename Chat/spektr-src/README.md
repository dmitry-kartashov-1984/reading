# Спектр — исходники главы-тренажёра

Автономное учебное HTML-приложение: чтение главы по параграфам и абзацам, вопросы с порогом 3 из 4, повторные попытки, контрольный круг, цветная карта текста по попыткам и график успеваемости с коэффициентом корреляции Пирсона.

## Файлы

- `index.html` — оболочка страницы, подключает стили и скрипты.
- `styles-base.css`, `styles-screens.css`, `styles-finish.css` — оформление.
- `data-base.js`, `data-p1.js`, `data-p2.js`, `data-p3.js` — текст главы и 36 вопросов.
- `app-core.js` — состояние, шкала цветов, статистика, сохранение прогресса.
- `app-views.js`, `app-views2.js` — экраны чтения, вопросов, попыток и контрольного круга.
- `app-actions.js` — переходы, проверка ответов, повторы и сдача.
- `app-results.js` — итоговая карта, график, таблица и экспорт JSON.
- `app-main.js` — делегирование событий и модальные окна.
- `verify-actions.json` — сценарий для штатного браузерного верификатора.

## Сборка и проверка

Готовый автономный файл лежит уровнем выше: `../spektr-reading-chapter.html`. Он собирается из `index.html` вместе со стилями и скриптами:

```text
multitool-node --skill websites site.cjs bundle spektr-src/index.html spektr-reading-chapter.html
multitool-node --skill websites site.cjs check spektr-reading-chapter.html
multitool-node --skill websites verify.cjs spektr-reading-chapter.html --actions spektr-src/verify-actions.json
```

После правок в исходниках повторите все три команды из корня рабочей папки. Прогресс пользователя хранится в `localStorage` под ключом `spektr-reading-chapter-v1`; при недоступности хранилища приложение продолжает работать в памяти.
