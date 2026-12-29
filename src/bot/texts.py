"""All user-facing strings (RU)."""

# Общие
START_GREETING = (
    "Привет! Я бот уведомлений турниров.\n\n"
    "Подпишись на интересующие турниры, и я буду присылать тебе обновления."
)
MAIN_MENU = "Главное меню:"
BACK = "⬅️ Назад"
CANCEL = "❌ Отмена"
BTN_TO_MAIN_MENU = "🏠 Главное меню"
CANCELLED = "Отменено."
NO_ACTIVE_TOURNAMENTS = "Сейчас нет активных турниров."
NO_SUBSCRIPTIONS = "У тебя пока нет подписок."
NOT_AUTHORIZED = "Команда недоступна."

# Пользовательские кнопки
BTN_TOURNAMENTS = "📋 Турниры"
BTN_MY_SUBS = "✅ Мои подписки"
BTN_SUBSCRIBE = "➕ Подписаться"
BTN_UNSUBSCRIBE = "➖ Отписаться"

def render_card(name: str, description: str, *, closed: bool = False) -> str:
    import html

    safe_name = html.escape(name)
    label = " [Закрыт]" if closed else ""
    body = description if description else "—"
    return f"<b>{safe_name}</b>{label}\n\n{body}"
SUBSCRIBED = "✅ Подписка оформлена."
UNSUBSCRIBED = "❎ Подписка отменена."

# Админ
ADMIN_MENU = "🛠 Админ-меню:"
ORGANIZER_MENU = "📢 Меню организатора:"
BTN_ADMIN_ADD = "➕ Добавить турнир"
BTN_ADMIN_MANAGE = "📝 Управление турнирами"
BTN_ADMIN_BROADCAST = "📢 Рассылка"
BTN_ADMIN_PLAYERS = "👥 Игроки"
BTN_ADMIN_ORGANIZERS = "👨‍💼 Организаторы"

# Игроки (админ)
PLAYERS_LIST_HEADER = "Игроки: всего <b>{total}</b>, страница <b>{page}/{pages}</b>"
PLAYERS_LIST_EMPTY = "Пока никто не запускал бота."
BTN_PREV_PAGE = "◀️"
BTN_NEXT_PAGE = "▶️"
BTN_SEARCH = "🔍 Поиск"
SEARCH_ENTER_QUERY = (
    "Введите запрос для поиска по @username, имени или Telegram ID:"
)
SEARCH_RESULTS_HEADER = "Найдено: <b>{n}</b>"
SEARCH_NO_RESULTS = "По запросу «{q}» ничего не найдено."

PLAYER_CARD = (
    "👤 <b>{display_name}</b>\n"
    "ID: <code>{user_id}</code>\n"
    "{username_line}"
    "Регистрация: {created_at}\n"
    "Статус: {status}\n"
    "Подписок: <b>{subs}</b>"
)
PLAYER_STATUS_OK = "🟢 активен"
PLAYER_STATUS_BLOCKED = "⚪ заблокировал бота"
PLAYER_STATUS_BANNED = "🚫 забанен"
BTN_BAN = "🚫 Забанить"
BTN_UNBAN = "♻️ Разбанить"
BTN_PLAYER_ADD_SUB = "➕ Подписать на турнир"
BTN_PLAYER_SUBS = "📋 Подписки игрока"
PLAYER_BANNED = "Игрок забанен."
PLAYER_UNBANNED = "Игрок разбанен."
PLAYER_SELF_BAN_FORBIDDEN = "Нельзя забанить самого себя."
PLAYER_CHOOSE_TOURNAMENT = "Выберите турнир для подписки:"
PLAYER_SUBSCRIBED = "Игрок подписан на «{name}»."
PLAYER_NO_SUBS = "У игрока нет подписок."
PLAYER_SUBS_LIST = "Подписки игрока:"
PLAYER_UNSUBSCRIBED = "Подписка на «{name}» снята."
NO_ACTIVE_TOURNAMENTS_ADMIN = "Сейчас нет активных турниров. Сначала создай или открой турнир."

# Бан игрока — что видит сам игрок
BANNED_NOTICE = "Вы заблокированы администратором."

# Вопросы по регламенту
BTN_RULES = "⚖️ Вопрос по регламенту"
RULES_UNAVAILABLE = "Ответы по регламенту временно недоступны."
RULES_ENTER_QUESTION = (
    "Задайте вопрос по регламенту одним сообщением.\n\n"
    "Например: «Какой штраф за опоздание на игру?»"
)
RULES_TEXT_EXPECTED = "Пришлите вопрос текстом:"
RULES_TOO_LONG = "Вопрос слишком длинный (максимум {limit} символов). Сформулируйте короче:"
RULES_BUSY = "⏳ Ещё отвечаю на предыдущий вопрос. Подождите немного."
RULES_SEARCHING = "🔎 Смотрю регламент…"
RULES_FAILED = "⚠️ Не удалось получить ответ. Попробуйте позже."

# Регламент (только админ)
BTN_ADMIN_REGULATION = "⚖️ Регламент"
BTN_REGULATION_REFRESH = "🔄 Обновить регламент"
REGULATION_STATUS = (
    "⚖️ Регламент загружен.\n\n"
    "Обновлён: <b>{when}</b> ({tz})\n"
    "Символов: <b>{chars}</b>\n\n"
    "Раз в неделю обновляется сам."
)
REGULATION_NOT_LOADED = "⚖️ Регламент ещё не загружен."
REGULATION_WARN_NO_KEY = "\n\n⚠️ Не задан OPENCODE_API_KEY — бот не сможет отвечать."
REGULATION_LOADING = "⏳ Загружаю регламент…"
REGULATION_UPDATED = "✅ Обновлено."
REGULATION_FAILED = "❌ Не обновлено: {error}"
REGULATION_ERR_NO_DOC_ID = "не задан GOOGLE_DOC_ID."
REGULATION_ERR_NO_ACCESS = (
    "Google не отдал документ. Проверьте GOOGLE_DOC_ID и доступ "
    "«Все, у кого есть ссылка»."
)
REGULATION_ERR_NETWORK = "нет связи с Google ({error}). Попробуйте позже."
REGULATION_ERR_EMPTY = "документ пустой."

# Обращения (пользователь)
BTN_INQUIRY_SK = "📨 Обратиться в СК"
BTN_INQUIRY_DK = "📨 Обратиться в ДК"
INQUIRY_LABEL = {"sk": "СК", "dk": "ДК"}
INQUIRY_UNAVAILABLE = "Обращение в {label} временно недоступно — получатели не настроены."
INQUIRY_ENTER_MESSAGE = (
    "Опишите ваше обращение в {label}.\n\n"
    "Можно прислать текст, фото или документ с подписью. "
    "Сообщение будет переслано получателям как есть."
)
INQUIRY_PREVIEW = "👆 Превью обращения выше.\n\nОтправить?"
INQUIRY_SENT = "✅ Обращение в {label} отправлено."
INQUIRY_SEND_FAILED = "⚠️ Не удалось доставить ни одному получателю. Попробуйте позже."
INQUIRY_HEADER = (
    "📨 Новое обращение [<b>{label}</b>]\n"
    "От: {username_line}"
    "ID: <code>{user_id}</code>\n"
    "Имя: {first_name}"
)

# Действия получателя над обращением
INQUIRY_RECIPIENT_BTN_REPLY = "📩 Ответить"
INQUIRY_RECIPIENT_BTN_BAN = "🚫 Забанить"
INQUIRY_ACTION_NOT_AUTHORIZED = (
    "Только получатель обращения или админ может это сделать."
)

INQUIRY_REPLY_PROMPT = (
    "Напишите ответ игроку. Можно прислать текст, фото или документ "
    "с подписью и форматированием. Игрок получит ответ через бота."
)
INQUIRY_REPLY_SENT = "✅ Ответ доставлен."
INQUIRY_REPLY_FAILED = (
    "⚠️ Не удалось доставить ответ (возможно, игрок заблокировал бота)."
)
INQUIRY_REPLY_HEADER = "✉️ Ответ на ваше обращение в <b>{label}</b>:"

INQUIRY_BAN_CONFIRM = (
    "Забанить отправителя?\n\n"
    "Игрок будет полностью заблокирован — не сможет писать боту, "
    "не получит никаких рассылок. Разбанить сможет только админ."
)
INQUIRY_BAN_DONE = "🚫 Игрок забанен."
INQUIRY_BAN_CANCELLED = "Бан отменён."
INQUIRY_BAN_SELF_FORBIDDEN = "Нельзя забанить самого себя."
INQUIRY_BAN_ADMIN_FORBIDDEN = "Нельзя забанить администратора."

# Обращения (админ)
BTN_ADMIN_INQUIRY = "📨 Получатели обращений"
INQUIRY_ADMIN_MENU = "Получатели обращений — выберите тип:"
BTN_INQUIRY_ADMIN_SK = "📋 СК"
BTN_INQUIRY_ADMIN_DK = "📋 ДК"
INQUIRY_ADMIN_LIST_HEADER = "Получатели <b>{label}</b>: <b>{n}</b>"
INQUIRY_ADMIN_LIST_EMPTY = "Получатели <b>{label}</b> не настроены."
BTN_INQUIRY_ADD = "➕ Добавить"
INQUIRY_PICK_HEADER = "Выберите игрока для добавления в <b>{label}</b> (стр. {page}/{pages}):"
INQUIRY_PICK_EMPTY = "Нет ни одного игрока — список пуст."
INQUIRY_RECIPIENT_ADDED = "Добавлен в получатели {label}."
INQUIRY_RECIPIENT_ALREADY = "Этот игрок уже в получателях {label}."
INQUIRY_RECIPIENT_REMOVE_CONFIRM = "Удалить {who} из получателей {label}?"
INQUIRY_RECIPIENT_REMOVED = "Удалён из получателей {label}."
BTN_YES = "Да"
BTN_NO = "Нет"

# Организаторы (только админ)
ORGANIZERS_LIST_HEADER = "Организаторы: <b>{n}</b>"
ORGANIZERS_LIST_EMPTY = "Организаторов нет."
BTN_ORGANIZER_ADD = "➕ Добавить организатора"
BTN_ORGANIZER_SEARCH = "🔍 По @username / ID"
ORGANIZER_PICK_HEADER = "Выберите игрока (стр. {page}/{pages}) или введите вручную:"
ORGANIZER_PICK_EMPTY = "Игроков нет — попросите кандидата сначала запустить бота (/start)."
ORGANIZER_SEARCH_PROMPT = (
    "Введите @username (можно без @), имя или Telegram ID. "
    "Кандидат должен быть зарегистрирован в боте (хоть раз сделал /start)."
)
ORGANIZER_SEARCH_NOT_FOUND = "По запросу «{q}» ничего не найдено."
ORGANIZER_SEARCH_RESULTS = "Найдено: <b>{n}</b>. Выберите кандидата:"
ORGANIZER_ADDED = "Добавлен в организаторы."
ORGANIZER_ALREADY = "Этот игрок уже организатор."
ORGANIZER_REMOVE_CONFIRM = "Снять {who} с роли организатора?"
ORGANIZER_REMOVED = "Снят с роли организатора."

# Кастомные кнопки меню (только админ)
BTN_ADMIN_MENU_BUTTONS = "📌 Кнопки меню"
MENU_BUTTONS_LIST_HEADER = "Кастомные кнопки в главном меню: <b>{n}</b>"
MENU_BUTTONS_LIST_EMPTY = "Кастомные кнопки не настроены."
BTN_MENU_BUTTON_ADD = "➕ Добавить кнопку"
MENU_BUTTON_CARD = (
    "Кнопка #{id}\n"
    "Текст: {text}\n"
    "URL: <code>{url}</code>"
)
MENU_BUTTON_ENTER_TEXT = (
    "Введите текст кнопки (можно с эмодзи в начале, например «📺 Стрим»):"
)
MENU_BUTTON_ENTER_URL = (
    "Введите URL — должен начинаться с http:// или https://:"
)
MENU_BUTTON_INVALID_URL = "URL должен начинаться с http:// или https://. Введите ещё раз:"
MENU_BUTTON_TEXT_EMPTY = "Текст не может быть пустым. Введите ещё раз:"
MENU_BUTTON_ADDED = "Кнопка добавлена."
MENU_BUTTON_UPDATED = "Кнопка обновлена."
MENU_BUTTON_DELETED = "Кнопка удалена."
BTN_MENU_BUTTON_EDIT_TEXT = "✏️ Текст"
BTN_MENU_BUTTON_EDIT_URL = "✏️ URL"
BTN_MENU_BUTTON_UP = "⬆️"
BTN_MENU_BUTTON_DOWN = "⬇️"
BTN_MENU_BUTTON_DELETE = "🗑 Удалить"
MENU_BUTTON_DELETE_CONFIRM = "Удалить кнопку «{text}»?"

# Кнопки в рассылке (per-broadcast)
BTN_BROADCAST_ADD_BUTTON = "➕ Добавить кнопку"
BTN_BROADCAST_RESET_BUTTONS = "🗑 Сбросить кнопки"
BROADCAST_PREVIEW_WITH_BUTTONS = (
    "👆 Превью сообщения выше.\n\n"
    "Получателей: <b>{count}</b>\n"
    "Кнопок: <b>{buttons}</b>\n\n"
    "Отправить?"
)
BROADCAST_BUTTON_ENTER_TEXT = (
    "Введите текст кнопки (можно с эмодзи):"
)
BROADCAST_BUTTON_ENTER_URL = (
    "Введите URL — должен начинаться с http:// или https://:"
)
BROADCAST_BUTTONS_RESET = "Кнопки сброшены."

# Добавление турнира
ADD_ENTER_NAME = "Введите название турнира:"
ADD_ENTER_DESCRIPTION = (
    "Введите описание турнира (можно использовать markdown-форматирование):"
)
ADD_PREVIEW = "Превью карточки:\n\n{card}\n\nСохранить?"
ADD_SAVED = "Турнир добавлен."
BTN_SAVE = "✅ Сохранить"

# Редактирование
BTN_EDIT_NAME = "✏️ Название"
BTN_EDIT_DESCRIPTION = "✏️ Описание"
BTN_CLOSE = "🔒 Закрыть"
BTN_OPEN = "🔓 Открыть"
EDIT_ENTER_NAME = "Введите новое название:"
EDIT_ENTER_DESCRIPTION = "Введите новое описание:"
EDIT_SAVED = "Изменения сохранены."
TOURNAMENT_OPENED = "Турнир открыт."
TOURNAMENT_CLOSED = "Турнир закрыт."

# Рассылка
BROADCAST_CHOOSE_AUDIENCE = "Выберите аудиторию для рассылки:"
BTN_AUDIENCE_ALL = "👥 Все пользователи"
BROADCAST_SEND_MESSAGE = (
    "Пришлите сообщение для рассылки.\n\n"
    "Можно использовать markdown-форматирование и одну картинку (с подписью). "
    "Сообщение будет скопировано получателям как есть."
)
BROADCAST_PREVIEW = "👆 Превью сообщения выше.\n\nПолучателей: <b>{count}</b>.\n\nОтправить?"
BTN_SEND = "✅ Отправить"
BROADCAST_NO_RECIPIENTS = "Получателей нет. Рассылка не запущена."
BROADCAST_CAPTION_TOO_LONG = (
    "⚠️ Подпись к медиа слишком длинная: <b>{length}</b> симв. "
    "Лимит для ботов — <b>{limit}</b> симв. "
    "(в приложении с Premium лимит выше, но скопировать такое сообщение бот не сможет).\n\n"
    "Сократите подпись или отправьте картинку и текст двумя сообщениями, "
    "после чего пришлите сообщение для рассылки заново."
)
BROADCAST_STARTED = "Рассылка запущена. Жди отчёт по завершении."
BROADCAST_REPORT = (
    "📬 Рассылка завершена.\n\n"
    "✅ Отправлено: <b>{sent}</b>\n"
    "🚫 Заблокировали бота: <b>{blocked}</b>\n"
    "⚠️ Ошибки: <b>{errors}</b>"
)
BROADCAST_REPORT_ABORTED = (
    "⛔️ Рассылка остановлена: Telegram отклонил само сообщение "
    "(<code>{reason}</code>).\n\n"
    "✅ Успели отправить: <b>{sent}</b>\n"
    "🚫 Заблокировали бота: <b>{blocked}</b>\n"
    "⚠️ Ошибки: <b>{errors}</b>\n\n"
    "Исправьте сообщение или кнопки и запустите рассылку заново."
)

# Поздравления (только админ)
BTN_ADMIN_GREETINGS = "🎁 Поздравления"
BTN_PLAYER_GREET = "🎁 Поздравить"
BTN_GREETING_NEW = "➕ Новое поздравление"
BTN_GREETING_NEXT = "➡️ Дальше"
BTN_GREETING_NO_PHOTOS = "Без картинок"
BTN_GREETING_NO_LINK = "Без ссылки"
BTN_GREETING_SAVE = "✅ Запланировать"
BTN_GREETING_SHOW = "👁 Показать"
BTN_GREETING_AGAIN = "🔁 Такое же другому"
BTN_GREETING_DELETE = "🗑 Отменить отправку"
GREETINGS_LIST_HEADER = "🎁 Запланировано поздравлений: <b>{n}</b>"
GREETINGS_LIST_EMPTY = "🎁 Запланированных поздравлений нет."
GREETING_CARD = "🎁 Поздравление #{id}\n\nКому: <b>{name}</b>\nКогда: <b>{when}</b>"
GREETING_PICK_RECIPIENT = (
    "Кого поздравляем? Всего игроков: <b>{total}</b>, страница <b>{page}/{pages}</b>.\n\n"
    "Выберите из списка или пришлите @username, имя либо Telegram ID для поиска."
)
GREETING_PICK_EMPTY = "Пока никто не запускал бота — поздравлять некого."
GREETING_SEARCH_RESULTS = "Найдено: <b>{n}</b>. Выберите получателя или уточните запрос:"
GREETING_SEARCH_EMPTY = "По запросу «{q}» ничего не найдено. Попробуйте ещё раз:"
GREETING_RECIPIENT_BANNED = "Этот игрок забанен — поздравление он не получит."
GREETING_ENTER_PHOTOS = (
    "Кому: <b>{name}</b>\n\n"
    "Пришлите одну или две картинки. Можно сразу вместе, альбомом, и с подписью — "
    "она станет текстом поздравления."
)
GREETING_PHOTO_ONE = "Картинка 1 из 2 принята. Пришлите вторую или нажмите «Дальше»."
GREETING_PHOTO_EXPECTED = (
    "Жду картинку. Отправьте её как фото, а не как файл, или нажмите кнопку ниже."
)
GREETING_ENTER_TEXT = (
    "Пришлите текст поздравления. Жирный, курсив, ссылки в тексте и другое "
    "форматирование Telegram сохранятся."
)
GREETING_TEXT_EXPECTED = "Жду текст поздравления обычным сообщением:"
GREETING_ENTER_LINK = (
    "Пришлите ссылку (http:// или https://) — она встанет в конце текста. "
    "Или нажмите «Без ссылки»."
)
GREETING_LINK_INVALID = (
    "Не похоже на ссылку. Нужен адрес целиком, например https://example.com/gift:"
)
GREETING_TOO_LONG = (
    "⚠️ Слишком длинно: <b>{length}</b> симв. вместе со ссылкой, "
    "лимит Telegram — <b>{limit}</b>."
)
GREETING_ENTER_DATE = (
    "Когда отправить? Формат: <code>31.12.2026 23:59</code> или <code>31.12 23:59</code> "
    "(без года — ближайшая такая дата).\n\n"
    "Часовой пояс: <b>{tz}</b>, сейчас там {now}."
)
GREETING_DATE_INVALID = "Не понял дату. Пример: <code>31.12.2026 23:59</code>. Введите ещё раз:"
GREETING_DATE_PAST = "Это время уже прошло. Введите дату в будущем:"
GREETING_CONFIRM = (
    "👆 Так это увидит получатель.\n\n"
    "Кому: <b>{name}</b>\n"
    "Когда: <b>{when}</b>{warning}\n\n"
    "Запланировать?"
)
GREETING_WARN_BLOCKED = (
    "\n\n⚠️ Игрок заблокировал бота. Поздравление дойдёт, только если он вернётся до отправки."
)
GREETING_PREVIEW_FAILED = (
    "⚠️ Telegram не принял это сообщение (<code>{error}</code>). Создайте поздравление заново."
)
GREETING_SAVED = "✅ Запланировано.\n\nКому: <b>{name}</b>\nКогда: <b>{when}</b>"
GREETING_CANCEL_CONFIRM = "Отменить поздравление для <b>{name}</b> ({when})?"
GREETING_CANCELLED = "Поздравление отменено."
GREETING_NOT_PENDING = "Это поздравление уже отправлено или отменено."
GREETING_BUTTON_STALE = "Эта кнопка устарела. Откройте «Поздравления» заново."
GREETING_REPORT_SENT = "🎁 Поздравление #{id} доставлено: <b>{name}</b>."
GREETING_REPORT_FAILED = (
    "⚠️ Поздравление #{id} для <b>{name}</b> не доставлено.\nПричина: {error}"
)
GREETING_ERR_BLOCKED = "получатель заблокировал бота"
GREETING_ERR_BANNED = "получатель забанен или удалён"
GREETING_ERR_TOO_LATE = "время отправки прошло больше суток назад, бот был недоступен"
GREETING_ERR_PARTIAL = "картинки ушли, а текст нет ({error})"
GREETING_ERR_INTERRUPTED = (
    "бот перезапустился во время отправки. Сообщение могло дойти, уточните у получателя"
)
