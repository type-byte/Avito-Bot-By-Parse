import re

# =====================
# Ссылки и файлы
# =====================
AVITO_MESSENGER_URL = "https://www.avito.ru/profile/messenger"
STATE_FILE = "state.json"
STATE_BACKUP_FILE = "state.json.backup"
COOKIE_FILE = "cookies.json"
DB_FILE = "data.json"

# Таймеры (сек)
TIME_3_MIN = 3 * 60
TIME_1_HOUR = 60 * 60
TIME_24_HOURS = 24 * 60 * 60
TIME_48_HOURS = 48 * 60 * 60


# =====================
# ПРОВЕРКА КОНТАКТОВ
# =====================
def has_contact(text: str) -> bool:
    if not text:
        return False

    text_lower = text.lower()

    # 1. Telegram (@username или t.me/...)
    if re.search(r"(?:@|t\.me\/)[a-zA-Z0-9_]{5,}", text_lower):
        return True

    # 2. Телефоны (Сложные и простые)
    # Ловит: +7(999)123-45-67, 89991234567, 79991234567
    # Логика: Начало с +7, 7 или 8, затем 10 цифр (с возможным мусором между ними)
    phone_pattern = r"(?:\+?7|8)[\s\-]*\(?\d{3}\)?[\s\-]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}"
    if re.search(phone_pattern, text):
        return True

    # 3. Сырой поиск 11 цифр подряд (для случаев типа 89876290760)
    # \b означает границу слова, чтобы не ловить цены типа 1000000000
    raw_digits = re.findall(r"\b[789]\d{10}\b", text)
    if raw_digits:
        return True

    # 4. Поиск по ключевым словам ("тел", "номер") + цифры
    keywords = ["тел", "номер", "ватсап", "вотсап", "звон", "связ", "whatsapp"]
    clean_digits = re.sub(r'\D', '', text)  # Оставляем только цифры

    # Если есть хотя бы 10 цифр и ключевое слово
    if len(clean_digits) >= 10 and any(w in text_lower for w in keywords):
        return True

    return False