"""Tarjimalar. Asosiy til: English, qo'shimcha: O'zbekcha, Русский.
Kalit sifatida inglizcha matnning o'zi ishlatiladi; tarjima topilmasa inglizcha ko'rinadi."""
SUPPORTED = ("en", "uz", "ru")

TRANSLATIONS = {
    "uz": {
        # --- Kirish ---
        "Log in": "Kirish", "Sign up": "Ro'yxatdan o'tish", "Sign in": "Kirish",
        "Please log in to continue to your account.": "Davom etish uchun akkauntingizga kiring.",
        "Create an account to save and review what you read.": "O'qiganlaringizni saqlash va takrorlash uchun akkaunt yarating.",
        "Your name": "Ismingiz", "Email": "Email", "Password": "Parol",
        "Show password": "Parolni ko'rsatish", "Hide password": "Parolni yashirish",
        "Keep me logged in": "Meni eslab qol", "or": "yoki",
        "Sign in with Google": "Google orqali kirish", "Continue with Google": "Google bilan davom etish",
        "Need an account?": "Akkauntingiz yo'qmi?", "Create one": "Yaratish", "Already have an account?": "Akkauntingiz bormi?",
        "Invalid email or password": "Email yoki parol noto'g'ri",
        "This email is already registered": "Bu email allaqachon ro'yxatdan o'tgan",
        "Please enter your name": "Ismingizni kiriting", "Please enter a valid email": "To'g'ri email kiriting",
        "Password must be 8–128 characters": "Parol 8–128 belgidan iborat bo'lishi kerak",
        "Too many attempts. Please try again in a few minutes.": "Urinishlar juda ko'p. Bir necha daqiqadan keyin qayta urinib ko'ring.",
        "Google sign-in failed. Please try again.": "Google orqali kirib bo'lmadi. Qayta urinib ko'ring.",
        "Your Google email is not verified.": "Google emailingiz tasdiqlanmagan.",
        "Please log in": "Avval tizimga kiring", "Session expired, please log in again": "Sessiya muddati tugadi, qaytadan kiring",
        # --- Ilova ---
        "Add Content": "Qo'shish", "New Notebook": "Yangi daftar", "New Note": "Yangi yozuv", "New Test": "Yangi test",
        "Quick Access": "Tezkor kirish", "Home": "Bosh sahifa", "Saved": "Saqlanganlar", "Tests": "Testlar",
        "Notebooks": "Daftarlar", "Trash": "Savat", "Settings": "Sozlamalar", "Menu": "Menyu", "Search": "Qidiruv",
        "Search highlights, notebooks and notes…": "Belgilar, daftarlar va eslatmalardan qidirish…",
        "Grid view": "Kartochkalar", "List view": "Ro'yxat", "e.g. Climate policy": "masalan: Iqlim siyosati",
        "Cancel": "Bekor qilish", "Create": "Yaratish", "Recents": "So'nggilar",
        "Nothing saved yet. Select text on any page and save it with the extension, or add a note.":
            "Hali hech narsa saqlanmagan. Istalgan sahifada matnni belgilab, kengaytma orqali saqlang yoki yozuv qo'shing.",
        "Star an item to find it here quickly.": "Yozuvni yulduzcha bilan belgilang, u shu yerda chiqadi.",
        "This notebook is empty.": "Bu daftar bo'sh.", "Results for “{q}”": "“{q}” bo'yicha natijalar",
        "Nothing found.": "Hech narsa topilmadi.",
        "Items in Trash are deleted forever after 30 days.": "Savatdagi yozuvlar 30 kundan keyin butunlay o'chiriladi.",
        "Trash is empty.": "Savat bo'sh.", "Empty Trash": "Savatni tozalash",
        "Delete everything in Trash forever?": "Savatdagi hamma narsa butunlay o'chirilsinmi?",
        "Notebook actions": "Daftar amallari", "Rename": "Nomini o'zgartirish", "Rename notebook": "Daftar nomini o'zgartirish",
        "Move to Trash": "Savatga o'tkazish",
        "Move this notebook and its items to Trash?": "Daftar va undagi yozuvlar savatga o'tkazilsinmi?",
        "Star": "Yulduzcha", "View": "Ko'rish", "Restore": "Tiklash", "Delete": "O'chirish",
        "Delete forever? This cannot be undone.": "Butunlay o'chirilsinmi? Buni qaytarib bo'lmaydi.",
        "Edit": "Tahrirlash", "More": "Yana", "Editing": "Tahrirlash", "Save": "Saqlash", "Title": "Sarlavha",
        "Notebook": "Daftar", "Explanation": "Izoh", "Examples": "Misollar", "In context": "Matndagi o'rni",
        "Link": "Havola", "Saved {date}": "Saqlangan: {date}", "Next review {date}": "Keyingi takrorlash: {date}",
        "Own Notes": "Mening eslatmalarim", "Add tag": "Teg qo'shish", "Remove tag": "Tegni olib tashlash",
        "new-tag": "yangi-teg", "Add note": "Eslatma qo'shish", "Delete note": "Eslatmani o'chirish",
        "Delete this note?": "Eslatma o'chirilsinmi?", "Write a note…": "Eslatma yozing…",
        "Click to write…": "Yozish uchun bosing…", "Something went wrong": "Xatolik yuz berdi",
        "Type": "Turi", "Term or abbreviation": "Atama yoki qisqartma", "Formula or unit": "Formula yoki birlik",
        "Sentence or passage": "Gap yoki parcha", "Term or passage": "Atama yoki parcha", "Source link": "Manba havolasi",
        "optional": "ixtiyoriy", "Tags": "Teglar", "comma separated": "vergul bilan ajrating",
        "Please enter a term or passage": "Atama yoki parchani kiriting", "Please add an explanation": "Izoh qo'shing",
        "Text is too long": "Matn juda uzun",
        "Link must start with http:// or https://": "Havola http:// yoki https:// bilan boshlanishi kerak",
        "Create a notebook first.": "Avval daftar yarating.", "Unknown kind": "Noma'lum tur", "Not found": "Topilmadi",
        "Notebook not found": "Daftar topilmadi", "Title cannot be empty": "Sarlavha bo'sh bo'lmasligi kerak",
        "Please enter a notebook name": "Daftar nomini kiriting", "Profile": "Profil", "Name": "Ism", "Language": "Til",
        "Signed in with Google": "Google orqali bog'langan", "Current password": "Joriy parol",
        "New password": "Yangi parol", "Update password": "Parolni yangilash", "Set password": "Parol o'rnatish",
        "You sign in with Google. Set a password to also sign in with email.":
            "Siz Google orqali kirasiz. Email bilan ham kirish uchun parol o'rnating.",
        "Your data": "Ma'lumotlaringiz",
        "Download all your notebooks, items, tags and notes.": "Barcha daftar, yozuv, teg va eslatmalaringizni yuklab oling.",
        "Download (JSON)": "Yuklab olish (JSON)", "Delete account": "Akkauntni o'chirish",
        "Your account and all data will be deleted forever. This cannot be undone.":
            "Akkaunt va barcha ma'lumotlar butunlay o'chiriladi. Buni qaytarib bo'lmaydi.",
        "Delete my account forever?": "Akkauntim butunlay o'chirilsinmi?", "Profile saved": "Profil saqlandi",
        "Password updated. Other devices were signed out.": "Parol yangilandi. Boshqa qurilmalardan chiqildi.",
        "Current password is incorrect": "Joriy parol noto'g'ri",
    },
    "ru": {
        # --- Kirish ---
        "Log in": "Вход", "Sign up": "Регистрация", "Sign in": "Войти",
        "Please log in to continue to your account.": "Войдите, чтобы продолжить работу с аккаунтом.",
        "Create an account to save and review what you read.": "Создайте аккаунт, чтобы сохранять и повторять прочитанное.",
        "Your name": "Ваше имя", "Email": "Email", "Password": "Пароль",
        "Show password": "Показать пароль", "Hide password": "Скрыть пароль",
        "Keep me logged in": "Запомнить меня", "or": "или",
        "Sign in with Google": "Войти через Google", "Continue with Google": "Продолжить с Google",
        "Need an account?": "Нет аккаунта?", "Create one": "Создать", "Already have an account?": "Уже есть аккаунт?",
        "Invalid email or password": "Неверный email или пароль",
        "This email is already registered": "Этот email уже зарегистрирован",
        "Please enter your name": "Введите имя", "Please enter a valid email": "Введите корректный email",
        "Password must be 8–128 characters": "Пароль должен содержать от 8 до 128 символов",
        "Too many attempts. Please try again in a few minutes.": "Слишком много попыток. Повторите через несколько минут.",
        "Google sign-in failed. Please try again.": "Не удалось войти через Google. Попробуйте ещё раз.",
        "Your Google email is not verified.": "Ваш email в Google не подтверждён.",
        "Please log in": "Сначала войдите в систему", "Session expired, please log in again": "Сессия истекла, войдите снова",
        # --- Ilova ---
        "Add Content": "Добавить", "New Notebook": "Новая тетрадь", "New Note": "Новая запись", "New Test": "Новый тест",
        "Quick Access": "Быстрый доступ", "Home": "Главная", "Saved": "Избранное", "Tests": "Тесты",
        "Notebooks": "Тетради", "Trash": "Корзина", "Settings": "Настройки", "Menu": "Меню", "Search": "Поиск",
        "Search highlights, notebooks and notes…": "Поиск по выделениям, тетрадям и заметкам…",
        "Grid view": "Плитка", "List view": "Список", "e.g. Climate policy": "например: Климатическая политика",
        "Cancel": "Отмена", "Create": "Создать", "Recents": "Недавние",
        "Nothing saved yet. Select text on any page and save it with the extension, or add a note.":
            "Пока ничего не сохранено. Выделите текст на любой странице и сохраните его через расширение или добавьте запись.",
        "Star an item to find it here quickly.": "Отметьте запись звёздочкой, чтобы быстро находить её здесь.",
        "This notebook is empty.": "Эта тетрадь пуста.", "Results for “{q}”": "Результаты по запросу «{q}»",
        "Nothing found.": "Ничего не найдено.",
        "Items in Trash are deleted forever after 30 days.": "Записи в корзине удаляются навсегда через 30 дней.",
        "Trash is empty.": "Корзина пуста.", "Empty Trash": "Очистить корзину",
        "Delete everything in Trash forever?": "Удалить всё из корзины навсегда?",
        "Notebook actions": "Действия с тетрадью", "Rename": "Переименовать", "Rename notebook": "Переименовать тетрадь",
        "Move to Trash": "В корзину",
        "Move this notebook and its items to Trash?": "Переместить тетрадь и её записи в корзину?",
        "Star": "В избранное", "View": "Открыть", "Restore": "Восстановить", "Delete": "Удалить",
        "Delete forever? This cannot be undone.": "Удалить навсегда? Это действие нельзя отменить.",
        "Edit": "Редактировать", "More": "Ещё", "Editing": "Редактирование", "Save": "Сохранить", "Title": "Заголовок",
        "Notebook": "Тетрадь", "Explanation": "Объяснение", "Examples": "Примеры", "In context": "В контексте",
        "Link": "Ссылка", "Saved {date}": "Сохранено: {date}", "Next review {date}": "Следующее повторение: {date}",
        "Own Notes": "Мои заметки", "Add tag": "Добавить тег", "Remove tag": "Удалить тег", "new-tag": "новый-тег",
        "Add note": "Добавить заметку", "Delete note": "Удалить заметку", "Delete this note?": "Удалить эту заметку?",
        "Write a note…": "Напишите заметку…", "Click to write…": "Нажмите, чтобы написать…",
        "Something went wrong": "Что-то пошло не так", "Type": "Тип", "Term or abbreviation": "Термин или аббревиатура",
        "Formula or unit": "Формула или единица", "Sentence or passage": "Предложение или фрагмент",
        "Term or passage": "Термин или фрагмент", "Source link": "Ссылка на источник", "optional": "необязательно",
        "Tags": "Теги", "comma separated": "через запятую", "Please enter a term or passage": "Введите термин или фрагмент",
        "Please add an explanation": "Добавьте объяснение", "Text is too long": "Текст слишком длинный",
        "Link must start with http:// or https://": "Ссылка должна начинаться с http:// или https://",
        "Create a notebook first.": "Сначала создайте тетрадь.", "Unknown kind": "Неизвестный тип",
        "Not found": "Не найдено", "Notebook not found": "Тетрадь не найдена",
        "Title cannot be empty": "Заголовок не может быть пустым", "Please enter a notebook name": "Введите название тетради",
        "Profile": "Профиль", "Name": "Имя", "Language": "Язык", "Signed in with Google": "Связан с Google",
        "Current password": "Текущий пароль", "New password": "Новый пароль", "Update password": "Обновить пароль",
        "Set password": "Задать пароль",
        "You sign in with Google. Set a password to also sign in with email.":
            "Вы входите через Google. Задайте пароль, чтобы входить и по email.",
        "Your data": "Ваши данные",
        "Download all your notebooks, items, tags and notes.": "Скачайте все тетради, записи, теги и заметки.",
        "Download (JSON)": "Скачать (JSON)", "Delete account": "Удалить аккаунт",
        "Your account and all data will be deleted forever. This cannot be undone.":
            "Аккаунт и все данные будут удалены навсегда. Это действие нельзя отменить.",
        "Delete my account forever?": "Удалить мой аккаунт навсегда?", "Profile saved": "Профиль сохранён",
        "Password updated. Other devices were signed out.": "Пароль обновлён. На других устройствах выполнен выход.",
        "Current password is incorrect": "Неверный текущий пароль",
    },
}


def t(text: str, lang: str) -> str:
    return TRANSLATIONS.get(lang, {}).get(text, text)


def pick_lang(request) -> str:
    code = request.cookies.get("lang")
    return code if code in SUPPORTED else "en"      # asosiy til: English


def i18n_context(request) -> dict:
    lang = pick_lang(request)

    def _(text: str, **kw) -> str:
        s = t(text, lang)
        return s.format(**kw) if kw else s

    return {"lang": lang, "_": _}

TRANSLATIONS["uz"].update({
    # Tests
    "Test": "Test", "Test result": "Test natijasi", "All notebooks": "Barcha daftarlar",
    "{total} items · {due} due now": "{total} ta yozuv · hozir takrorlash: {due}",
    "Flashcards": "Kartochkalar", "Take a test": "Test ishlash",
    "Nothing to review yet. Save terms or passages with the extension first.":
        "Hali takrorlash uchun yozuv yo'q. Avval kengaytma orqali atama yoki parcha saqlang.",
    "{n} left": "Qoldi: {n}", "Term": "Atama", "Formula": "Formula", "Passage": "Parcha",
    "Show answer": "Javobni ko'rish", "Again": "Bilmadim", "Hard": "Qiyin", "Good": "Yaxshi", "Easy": "Oson",
    "{n} min": "{n} daq", "{n} h": "{n} soat", "{n} d": "{n} kun", "{n} mo": "{n} oy",
    "All caught up!": "Hammasi takrorlandi!", "Next card in {wait}": "Keyingi kartochka: {wait} o'tgach",
    "Check answers": "Tekshirish", "{i} of {n}": "{i}/{n}",
    "Not enough items for a test yet: you need at least 2 different items of the same type.":
        "Test uchun yozuvlar yetarli emas: bir xil turdagi kamida 2 ta har xil yozuv kerak.",
    "Which term matches this meaning?": "Bu qaysi atamaning ma'nosi?",
    "Which term best completes this passage?": "Parchani qaysi atama mazmunan to'g'ri to'ldiradi?",
    "What does this idea mean in this context?": "Bu fikr ushbu kontekstda nimani anglatadi?",
    "Which passage does this explanation belong to?": "Bu izoh qaysi parchaga tegishli?",
    "Items you missed will come back in flashcards in 10 minutes.":
        "Xato javob berilgan yozuvlar 10 daqiqadan keyin kartochkalarda qayta chiqadi.",
    "Your answer: {a}": "Sizning javobingiz: {a}", "Correct answer: {a}": "To'g'ri javob: {a}",
    "Details": "Batafsil",
    # Email va PDF
    "Change email": "Emailni o'zgartirish", "New email": "Yangi email",
    "Confirm with your current password.": "Joriy parolingiz bilan tasdiqlang.", "Email updated": "Email yangilandi",
    "Google sign-in keeps working after you change your email.":
        "Emailni o'zgartirgandan keyin ham Google orqali kirish ishlayveradi.",
    "Download all your notebooks as a PDF.": "Barcha daftarlaringizni PDF ko'rinishida yuklab oling.",
    "Download (PDF)": "Yuklab olish (PDF)", "Export PDF": "PDF'ga eksport",
    "{name} · exported {date} · {n} items": "{name} · {date} · {n} ta yozuv", "{n} items": "{n} ta yozuv",
})

TRANSLATIONS["ru"].update({
    # Tests
    "Test": "Тест", "Test result": "Результат теста", "All notebooks": "Все тетради",
    "{total} items · {due} due now": "Записей: {total} · к повторению: {due}",
    "Flashcards": "Карточки", "Take a test": "Пройти тест",
    "Nothing to review yet. Save terms or passages with the extension first.":
        "Пока нечего повторять. Сначала сохраните термины или фрагменты через расширение.",
    "{n} left": "Осталось: {n}", "Term": "Термин", "Formula": "Формула", "Passage": "Фрагмент",
    "Show answer": "Показать ответ", "Again": "Не помню", "Hard": "Трудно", "Good": "Хорошо", "Easy": "Легко",
    "{n} min": "{n} мин", "{n} h": "{n} ч", "{n} d": "{n} дн", "{n} mo": "{n} мес",
    "All caught up!": "Всё повторено!", "Next card in {wait}": "Следующая карточка через {wait}",
    "Check answers": "Проверить", "{i} of {n}": "{i} из {n}",
    "Not enough items for a test yet: you need at least 2 different items of the same type.":
        "Недостаточно записей для теста: нужно минимум 2 разные записи одного типа.",
    "Which term matches this meaning?": "Какому термину соответствует это значение?",
    "Which term best completes this passage?": "Какой термин лучше всего подходит по смыслу?",
    "What does this idea mean in this context?": "Что означает эта идея в данном контексте?",
    "Which passage does this explanation belong to?": "К какому фрагменту относится это объяснение?",
    "Items you missed will come back in flashcards in 10 minutes.":
        "Записи с ошибками снова появятся в карточках через 10 минут.",
    "Your answer: {a}": "Ваш ответ: {a}", "Correct answer: {a}": "Правильный ответ: {a}",
    "Details": "Подробнее",
    # Email va PDF
    "Change email": "Изменить email", "New email": "Новый email",
    "Confirm with your current password.": "Подтвердите текущим паролем.", "Email updated": "Email обновлён",
    "Google sign-in keeps working after you change your email.":
        "Вход через Google продолжит работать после смены email.",
    "Download all your notebooks as a PDF.": "Скачайте все тетради в формате PDF.",
    "Download (PDF)": "Скачать (PDF)", "Export PDF": "Экспорт в PDF",
    "{name} · exported {date} · {n} items": "{name} · {date} · записей: {n}", "{n} items": "Записей: {n}",
})

TRANSLATIONS["uz"]["Log out"] = "Chiqish"
TRANSLATIONS["ru"]["Log out"] = "Выйти"
