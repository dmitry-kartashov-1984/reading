/* Содержание главы. Правильные ответы используются только для подсчёта и нигде не выводятся. */
(function () {
  'use strict';

  const KICKERS = [
    { name: 'Основа', bars: 1, note: 'главные понятия' },
    { name: 'Углубление', bars: 3, note: 'связи и механизмы' },
    { name: 'Тонкости', bars: 5, note: 'пределы и синтез' }
  ];

  const Q_LEVELS = [
    { name: 'Узнавание', bars: 1 },
    { name: 'Понимание', bars: 2 },
    { name: 'Применение', bars: 3 },
    { name: 'Анализ', bars: 4 }
  ];

  function Q(prompt, options, correct) {
    return {
      prompt: prompt,
      options: options.map(function (text, index) {
        return { text: text, correct: index === correct };
      })
    };
  }

  window.SPEKTR = {
    title: 'Почему небо синее, а закат красный',
    chapterLabel: 'Глава 01 · Физика света',
    KICKERS: KICKERS,
    Q_LEVELS: Q_LEVELS,
    Q: Q,
    paragraphs: []
  };
})();
