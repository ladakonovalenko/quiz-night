// All user-facing text in one place. Edit wording here, not inside components.
export const uk = {
  appName: 'Quiz Night',

  common: {
    offline: 'Немає з’єднання. Застосунок запрацює, щойно мережа повернеться',
    save: 'Зберегти',
    saving: 'Зберігаю…',
    cancel: 'Скасувати',
    delete: 'Видалити',
    edit: 'Редагувати',
    add: 'Додати',
    back: 'Назад',
    close: 'Закрити',
    loading: 'Завантаження…',
    copy: 'Копіювати',
    copied: 'Скопійовано ✓',
    up: 'Вгору',
    down: 'Вниз',
    points: (n: number) => `${n} ${plural(n, 'бал', 'бали', 'балів')}`,
    seconds: (n: number) => `${n} с`,
    langLabel: 'Мова інтерфейсу',
    quote: (text: string) => `«${text}»`,
    confirmDelete: 'Точно видалити? Це не можна скасувати.',
  },

  home: {
    tagline: 'Квіз-вечори без паперових бланків',
    hostLink: 'Я ведучий',
    playLink: 'Ми команда',
    screenHint: 'Посилання для екрана в залі дає ведучий',
  },

  connection: {
    connecting: "З'єднання…",
    open: 'Онлайн',
    reconnecting: 'Перепідключення…',
    closed: "З'єднання закрито",
  },

  auth: {
    loginTitle: 'Вхід для ведучого',
    registerTitle: 'Реєстрація ведучого',
    email: 'Email',
    password: 'Пароль',
    passwordHint: 'Щонайменше 8 символів',
    displayName: "Ім'я ведучого",
    login: 'Увійти',
    register: 'Зареєструватися',
    toRegister: 'Ще немає акаунта? Зареєструватися',
    toLogin: 'Вже є акаунт? Увійти',
    logout: 'Вийти',
  },

  host: {
    title: 'Панель ведучого',
    myQuizzes: 'Мої квізи',
    newQuiz: 'Новий квіз',
    quizTitle: 'Назва квізу',
    noQuizzes: 'Квізів ще немає. Створіть перший!',
    stats: (rounds: number, questions: number) =>
      `${rounds} ${plural(rounds, 'раунд', 'раунди', 'раундів')} · ${questions} ${plural(questions, 'питання', 'питання', 'питань')}`,
    startGame: 'Нова гра',
    venue: 'Заклад (необовʼязково)',
    myGames: 'Мої ігри',
    noGames: 'Ігор ще не було.',
    gameStatus: { lobby: 'Лобі', in_progress: 'Іде гра', finished: 'Завершено' },
    open: 'Відкрити',
  },

  editor: {
    title: 'Редактор квізу',
    settings: 'Налаштування',
    description: 'Опис',
    defaultTime: 'Час на відповідь за замовчуванням, с',
    threshold: 'Поріг схожості для групування, %',
    thresholdHint: 'Вище — суворіше. 85 — добрий старт.',
    rounds: 'Раунди',
    newRound: 'Новий раунд',
    roundTitle: 'Назва раунду',
    addQuestion: 'Додати питання',
    noQuestions: 'У цьому раунді ще немає питань.',
    question: 'Питання',
    correctAnswer: 'Правильна відповідь',
    variants: 'Також зараховувати (кожен варіант з нового рядка)',
    time: 'Час, с (порожньо — як у квізі)',
    points: 'Бали',
    explanation: 'Пояснення (показується після відповіді)',
    saved: 'Збережено',
  },

  game: {
    code: 'Код гри',
    joinAt: 'Приєднуйтесь:',
    screenLink: 'Посилання для екрана в залі',
    screenLinkLost: 'Посилання показується лише один раз. Створіть нове — старе перестане працювати.',
    newScreenLink: 'Нове посилання для екрана',
    openScreen: 'Відкрити екран',
    teams: 'Команди',
    noTeams: 'Чекаємо на команди…',
    start: 'Почати гру',
    startNeedsTeams: 'Потрібна хоча б одна команда',
    finish: 'Завершити гру',
    finishConfirm: 'Завершити гру зараз?',
    round: (n: number, title: string) => `Раунд ${n} · ${title}`,
    questionOf: (n: number, total: number) => `Питання ${n} з ${total}`,
    answered: (a: number, b: number) => `Відповіли ${a} з ${b}`,
    closeQuestion: 'Закрити питання',
    openReview: 'Перевірити відповіді',
    timeUp: 'Час вийшов!',
    checking: 'Перевіряємо відповіді…',
    correctAnswerIs: 'Правильна відповідь',
    hostCorrect: 'Правильна відповідь (бачите тільки ви)',
    acceptedVariants: 'Також зараховується',
    review: 'Перевірка',
    noAnswers: 'Ніхто не відповів.',
    likelyCorrect: 'ймовірно правильно',
    accept: 'Зарахувати',
    reject: 'Не зараховувати',
    verdict: { pending: 'не перевірено', correct: 'зараховано', incorrect: 'не зараховано', mixed: 'частково' },
    pendingLeft: (n: number) => `Неперевірених груп: ${n}`,
    allJudged: 'Усі групи перевірено',
    groupsSummary: (answers: number, groups: number) => `Відповідей: ${answers} · груп: ${groups}`,
    variants: 'Варіанти',
    teamsInGroup: 'Команди',
    moreTeams: (n: number) => `ще ${n}`,
    perTeam: 'По командах',
    hideTeams: 'Сховати команди',
    hotkeys: '↑ ↓ — вибрати групу · Y — зарахувати · N — не зараховувати · Enter — по командах',
    revealHint: 'Кнопка стане активною, коли всі групи перевірено',
    judgeGroupAria: (verdict: string, answer: string) => `${verdict}: «${answer}»`,
    steps: {
      question_active: 'Питання',
      question_closed: 'Час вийшов',
      review: 'Перевірка',
      answer_revealed: 'Відкриття',
      leaderboard: 'Табло',
    },
    stepsLabel: 'Етапи питання',
    movedUp: (n: number) => `піднялися на ${n}`,
    movedDown: (n: number) => `опустилися на ${n}`,
    reveal: 'Показати відповідь',
    correctCount: (a: number, b: number) => `Правильно відповіли ${a} з ${b}`,
    showLeaderboard: 'Показати табло',
    next: 'Наступне питання',
    toFinal: 'До фіналу',
    leaderboard: 'Табло',
    final: 'Фінал',
    joinQr: 'QR-код: відкриває сторінку входу для команд',
    downloadReport: 'Завантажити результати (CSV)',
    downloadingReport: 'Готую…',
    place: (n: number) => `${n} місце`,
    noTeamsYet: 'Команд немає',
  },

  play: {
    title: 'Приєднатися до гри',
    codeLabel: 'Код гри',
    codePlaceholder: 'K7MP4Q',
    codeHint: 'Шість символів з екрана в залі',
    nameLabel: 'Назва команди',
    namePlaceholder: 'Нічні сови',
    join: 'Приєднатися',
    continueAs: (name: string) => `Продовжити як «${name}»`,
    otherTeam: 'Інша команда',
    waiting: 'Ви в грі! Чекаємо на старт…',
    teamsInGame: (n: number) => `Команд у грі: ${n}`,
    yourAnswer: 'Ваша відповідь',
    answerPlaceholder: 'Введіть відповідь',
    send: 'Надіслати',
    change: 'Змінити відповідь',
    accepted: 'Відповідь прийнята ✓',
    canChange: 'Можна змінити до кінця часу',
    noAnswer: 'Ви не відповіли на це питання',
    waitForResults: 'Чекаємо на результати…',
    correct: 'Правильно!',
    incorrect: 'Цього разу ні',
    plusPoints: (n: number) => `+${n}`,
    score: (n: number) => `Ваші бали: ${n}`,
    yourPlace: (place: number, score: number) => `Ви на ${place} місці · ${score} б.`,
    thanks: 'Дякуємо за гру!',
    sessionLost: 'Токен команди більше не дійсний. Приєднайтесь ще раз.',
    lookAtScreen: 'Питання вже на екрані в залі',
    offline: "Немає зв'язку. Перепідключаємось…",
    queued: (text: string) => `«${text}» чекає в черзі й піде сама, щойно з'явиться зв'язок`,
    queuedButton: 'У черзі…',
    queueDropped: "Зв'язок повернувся вже після кінця питання, тож відповідь не надіслано.",
    final: (place: number) => (place === 1 ? 'Ви перемогли!' : 'Гру завершено'),
  },

  screen: {
    title: 'Екран у залі',
    noToken: 'Відкрийте посилання для екрана, яке показує ведучий.',
    scanToJoin: 'Скануйте, щоб приєднатися',
    orGoTo: 'або введіть код на',
    podium: 'Переможці',
    format: (name: string) => `Формат екрана: ${name} · F — змінити`,
    formats: { projector: 'Проєктор', tv: 'Телевізор', hall: 'Великий зал' },
    formatPick: 'Формат екрана в залі',
    formatHint: 'Можна змінити й на самому екрані клавішею F',
    soundOn: 'Звук увімкнено · M',
    soundOff: 'Звук вимкнено · M',
    soundUnlock: 'Натисніть будь-де, щоб увімкнути звук',
  },

  apiStatus: {
    checking: "Перевіряю з'єднання з сервером…",
    ok: (version: string) => `Сервер працює · v${version}`,
    error: 'Сервер недоступний',
    waking: 'Сервер прокидається, це може тривати до хвилини…',
  },

  notFound: {
    title: 'Сторінку не знайдено',
    backHome: 'На головну',
  },

  // Error codes from the API and the game server -> human text.
  errors: {
    network_error: "Немає зв'язку з сервером. Якщо його щойно розбудили, зачекайте хвилину й спробуйте ще раз",
    invalid_credentials: 'Неправильний email або пароль',
    email_taken: 'Акаунт з таким email уже існує',
    validation_error: 'Перевірте введені дані',
    rate_limited: 'Забагато спроб. Зачекайте трохи',
    game_not_found: 'Гру з таким кодом не знайдено',
    team_name_taken: 'Така назва вже зайнята',
    game_full: 'У грі вже максимальна кількість команд',
    quiz_empty: 'Додайте хоча б одне питання',
    game_not_finished: 'Результати будуть, коли гра завершиться',
    quiz_has_games: 'Квіз уже використовувався в грі — його не можна видалити',
    question_has_answers: 'На це питання вже відповідали — його не можна видалити',
    round_has_answers: 'У цьому раунді вже є відповіді — його не можна видалити',
    no_teams: 'Чекаємо хоча б одну команду',
    unjudged_answers: 'Спершу перевірте всі відповіді',
    time_is_up: 'Час вийшов — відповідь не прийнято',
    question_closed: 'Питання вже закрите',
    empty: 'Відповідь порожня',
    too_long: 'Відповідь задовга (до 200 символів)',
    wrong_question: 'Це питання вже неактивне',
    forbidden: 'Немає прав на цю дію',
    invalid_transition: 'Зараз ця дія недоступна',
    service_unavailable: 'Сервер гри зараз не може дістатися до сховища. Спробуйте ще раз за мить',
    password_too_short: 'Пароль закороткий: щонайменше 8 символів',
    password_too_common: 'Цей пароль надто поширений: він є у списках витоків',
    password_entirely_numeric: 'Пароль не може складатися лише з цифр',
    password_too_similar: 'Пароль надто схожий на ваш email чи ім’я',
    invalid_server_message: 'Сервер надіслав те, чого застосунок не розуміє. Оновіть сторінку; якщо повториться — застосунок, можливо, застарів',
    internal_error: 'Щось пішло не так, спробуйте ще раз',
    not_authenticated: 'Увійдіть знову',
    invalid_token: 'Сесія закінчилась — увійдіть знову',
    4401: 'Доступ недійсний',
    4403: 'Це не ваша гра',
    4404: 'Гру не знайдено',
    4410: 'Гру перервано через перезапуск сервера',
  } as Record<string, string>,
} as const

/** The shape every language must have: same keys, same function parameters, any wording. */
type Widen<T> = T extends string
  ? string
  : T extends (...args: infer A) => infer R
    ? (...args: A) => Widen<R>
    : T extends object
      ? { readonly [K in keyof T]: Widen<T[K]> }
      : T
export type Messages = Widen<typeof uk>

// Kept for tests, which assert the Ukrainian text. App code imports from '../i18n' (live language).
export const t = uk

export function errorText(code: string | number, fallback?: string): string {
  return uk.errors[String(code)] ?? fallback ?? uk.errors.internal_error!
}

/** Ukrainian plural forms: 1 бал, 2 бали, 5 балів, 21 бал. */
export function plural(n: number, one: string, few: string, many: string): string {
  const mod10 = n % 10
  const mod100 = n % 100
  if (mod10 === 1 && mod100 !== 11) return one
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few
  return many
}
