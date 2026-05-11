import config as cfg

tests = [
    ("Привет, вот мой номер 89001234567", True),
    ("Звоните +7 (999) 111-22-33", True),
    ("Мой тг @super_manager", True),
    ("Пишите в t.me/manager", True),
    ("Цена дома 1 500 000 рублей", False),  # ЭТО НЕ ДОЛЖНО БЫТЬ КОНТАКТОМ
    ("Буду 25.12.2023", False),             # ЭТО ДАТА, НЕ КОНТАКТ
    ("Просто набор цифр 123456", False),
    ("Позвони мне", False),
    ("8-916-123-45-67", True)
]

print("--- ЗАПУСК ТЕСТА has_contact ---")
for text, expected in tests:
    result = cfg.has_contact(text)
    status = "✅ OK" if result == expected else "❌ ОШИБКА"
    print(f"[{status}] Текст: '{text}' -> {result}")