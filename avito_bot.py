import asyncio
import json
import time
import random
from playwright.async_api import async_playwright
import messages as msg
import config as cfg
import database as dbase

# Статусы диалога
STATUS_NEW = "new"
STATUS_WAIT_3_MIN = "wait_3_min"
STATUS_ACTIVE = "active"
STATUS_STOPPED = "stopped"


async def type_and_send(page, text):
    """
    Умная отправка: перебирает селекторы, имитирует человека.
    """
    try:
        # Варианты, как Авито называет поле ввода
        possible_selectors = [
            "textarea[data-marker='message-input/textarea']",
            "div[contenteditable='true'][data-marker='message-input/textarea']",  # Новый вариант
            "textarea[aria-label='Напишите сообщение...']",
            "textarea",
            "input[type='text']"
        ]

        input_box = None

        # Ищем живое поле
        for selector in possible_selectors:
            if await page.locator(selector).count() > 0:
                if await page.locator(selector).first.is_visible():
                    input_box = page.locator(selector).first
                    break

        if not input_box:
            print("❌ Ошибка: Поле ввода не найдено!")
            return

        # 1. Фокус
        await input_box.click()
        await asyncio.sleep(0.5)

        # 2. Печать (построчно с Shift+Enter для переноса)
        lines = text.split('\n')
        for i, line in enumerate(lines):
            # Печатаем строку
            await input_box.type(line, delay=30)

            # Если это не последняя строка, делаем перенос через Shift+Enter
            if i < len(lines) - 1:
                await page.keyboard.press("Shift+Enter")

        # 3. Отправка
        await asyncio.sleep(0.5)

        # Кнопка отправки или Enter
        send_btn = page.locator("button[data-marker='message-input/send-button']")
        if await send_btn.count() > 0 and await send_btn.is_visible():
            await send_btn.click()
        else:
            await page.keyboard.press("Enter")

        print(f"--> Отправлено: {text[:30].replace(chr(10), ' ')}...")

        # 4. Анти-спам пауза
        await asyncio.sleep(random.uniform(2, 4))

    except Exception as e:
        print(f"❌ Ошибка внутри type_and_send: {e}")


async def process_chat(page, chat_element, db):
    """Обработка одного чата"""
    print("   -> 🔍 Анализ чата...")

    # 1. Открываем чат
    try:
        await chat_element.scroll_into_view_if_needed()
        await chat_element.click(force=True)
        # Ждем загрузки (сообщение или поле ввода)
        await page.wait_for_selector("div[data-marker*='message'], textarea, div[contenteditable]", timeout=150000)
    except Exception as e:
        print(f"   ❌ Не удалось открыть чат: {e}")
        return

    # проверка что это не авито
    try:
        # Ищем элемент с именем собеседника (селектор с вашего скриншота)
        author_locator = page.locator("[data-marker='header/authorName']")

        if await author_locator.count() > 0:
            author_name = await author_locator.first.inner_text()
            author_name_lower = author_name.lower()

            # Список стоп-слов в имени аккаунта
            stop_words = ["авито", "avito", "поддержка", "support", "команда"]

            # Проверяем, есть ли хоть одно стоп-слово в имени
            if any(word in author_name_lower for word in stop_words):
                print(f"   🚫 Пропуск: Это системный чат ({author_name})")
                return  # Прерываем обработку этого диалога
    except Exception as e:
        print(f"   ⚠️ Не удалось проверить имя в шапке: {e}")


    # 2. Получаем ID (упрощенно)
    try:
        chat_id = page.url.split("/")[-1].split("?")[0]
        if "messages" in chat_id or "profile" in chat_id:  # Если URL странный
            chat_id = str(hash(await chat_element.inner_text()))
    except:
        chat_id = "unknown"

    # Инициализация БД
    if chat_id not in db:
        db[chat_id] = {
            "status": STATUS_NEW,
            "last_action_time": 0,
            "reminder_level": 0,
            "last_text": "",
            "last_our_message" : False
        }
    state = db[chat_id]

    if state["status"] == STATUS_STOPPED:
        print("   ⛔️ Статус STOPPED. Пропуск.")
        return

    # 3. Анализ сообщений
    # Ищем все элементы сообщений
    try:
        await page.wait_for_selector("div[data-marker*='message']", timeout=150000)
    except:
        pass  # Если таймаут, проверим count ниже

        # Локатор строго для сообщений
    messages_loc = page.locator("div[data-marker*='message']")
    count = await messages_loc.count()
    if count == 0:
        print("   ⚠️ Пустой чат (или сообщения не прогрузились).")
        return

    # Берем ИМЕННО ПОСЛЕДНЕЕ сообщение
    last_msg = messages_loc.last

    try:
        # Скроллим к сообщению, чтобы подгрузился текст (если ленивая загрузка)
        await last_msg.scroll_into_view_if_needed()
        await page.wait_for_timeout(6000)

        # Небольшая пауза для рендера текста
        await page.wait_for_timeout(700)
        last_text = await last_msg.inner_text()

        # Получаем HTML для проверки классов
        last_html = await last_msg.evaluate("el => el.outerHTML")
        # Приводим к нижнему регистру для удобства
        class_attr = (await last_msg.get_attribute("class") or "").lower()

    except Exception as e:
        print(f"   ❌ Ошибка чтения сообщения: {e}")
        return

    # === ОПРЕДЕЛЕНИЕ СВОЙ/ЧУЖОЙ ИЛИ АВИТО СПАМ ===
    is_out = False
    avito_base = False
    debug_reason = "unknown"
    # Ищем подстроки из твоих скриншотов
    # module-right -> Сообщение справа (ТВОЕ)
    # module-left  -> Сообщение слева (КЛИЕНТ)

    if "blue" in class_attr or "right" in class_attr:
        is_out = True
        debug_reason = "Нашел blue/right"
    elif last_text == msg.PROBLEM_MESSAGE1 or last_text == msg.PROBLEM_MESSAGE2:
        is_out = True
        debug_reason = "Нашел проблемное сообщение"
    elif "beige" in class_attr or "left" in class_attr:
        is_out = False
        debug_reason = "Нашел beige/left"
    else:
        # Резервный вариант по тексту
        if msg.is_bot_message(last_text) and last_text not in msg.CATALOG_KEYWORDS:
            is_out = True
            debug_reason = "Текст совпал с шаблоном"
        else:
            is_out = False  # По умолчанию считаем клиентом

    if last_text[:50].replace('\n', ' ') == msg.AVITO_ALARM_MESSAGE:
        avito_base = True

    sender_str = "Я 🤖" if is_out else "Клиент 👤" if not avito_base else "Авито Спам 👌"
    print(f"   📝 Последнее смс: {sender_str} | Причина: {debug_reason}")
    print(f"   💬 Текст: {last_text[:50].replace(chr(10), ' ')}...")

    # === ПРОВЕРКИ ===
    if avito_base:
        last_msg = messages_loc.nth(count - 5)

        try:
            # Скроллим к сообщению, чтобы подгрузился текст (если ленивая загрузка)
            await last_msg.scroll_into_view_if_needed()
            await page.wait_for_timeout(4000)

            # Небольшая пауза для рендера текста
            await page.wait_for_timeout(500)
            last_text = await last_msg.inner_text()

            # Получаем HTML для проверки классов
            last_html = await last_msg.evaluate("el => el.outerHTML")
            # Приводим к нижнему регистру для удобства
            class_attr = (await last_msg.get_attribute("class") or "").lower()

        except Exception as e:
            print(f"   ❌ Ошибка чтения сообщения: {e}")
            return

        if "blue" in class_attr or "right" in class_attr:
            is_out = True
            debug_reason = "Нашел blue/right"
        elif last_text == msg.PROBLEM_MESSAGE1 or last_text == msg.PROBLEM_MESSAGE2:
            is_out = True
            debug_reason = "Нашел проблемное сообщение"
        elif "beige" in class_attr or "left" in class_attr:
            is_out = False
            debug_reason = "Нашел beige/left"
        else:
            # Резервный вариант по тексту
            if msg.is_bot_message(last_text) and last_text not in msg.CATALOG_KEYWORDS:
                is_out = True
                debug_reason = "Текст совпал с шаблоном"
            else:
                is_out = False  # По умолчанию считаем клиентом

        sender_str = "Я 🤖" if is_out else "Клиент 👤"
        print(f"   📝 РЕАЛЬНОЕ Последнее смс: {sender_str} | Причина: {debug_reason}")
        print(f"   💬 РЕАЛЬНЫЙ Текст: {last_text[:50].replace(chr(10), ' ')}...")

    if not is_out:
        if cfg.has_contact(last_text):
            print("   🛑 Обнаружен контакт! Бот остановлен.")
            await type_and_send(page, msg.CONTACT_GET)
            state["status"] = STATUS_STOPPED
            return
        text_lower = last_text.lower()
        is_catalog = any(word in text_lower for word in msg.CATALOG_KEYWORDS)

        if state["last_our_message"] and not is_catalog:
            print("   🛑 Клиент ответил после наших сообщений! Бот остановлен.")
            state["status"] = STATUS_STOPPED
            return

        # Проверка на менеджера (Только если сообщение исходящее)
    if is_out:
        # Используем новую нормализацию для проверки
        if not msg.is_bot_message(last_text) and last_text.split('\n')[0] not in msg.ALL_PROBLEM_MESSAGES and last_text.split(' ')[0] != msg.PROBLEM_MESSAGE9:
            print("   🛑 Обнаружен ручной ответ менеджера. Бот остановлен.")
            state["status"] = STATUS_STOPPED
            return

    # === ЛОГИКА ОТВЕТОВ ===
    current_time = time.time()

    if not is_out:
        # Если последнее сообщение от КЛИЕНТА
        # Проверяем, изменилось ли сообщение с прошлого раза
        if last_text != state["last_text"]:
            text_lower = last_text.lower()

            # Проверка на ключевые слова
            is_catalog = any(word in text_lower for word in msg.CATALOG_KEYWORDS)

            if is_catalog:
                print("   ⚡️ Запрос каталога!")
                await type_and_send(page, msg.MSG_CATALOG_START)
                await type_and_send(page, msg.MSG_CATALOG_LINK)
                state["status"] = STATUS_WAIT_3_MIN
                state["last_our_message"] = True

            else:
                print("   ⚡️ Обычный ответ.")
                await type_and_send(page, msg.MSG_DEFAULT_GREETING)
                state["status"] = STATUS_ACTIVE
                state["reminder_level"] = 0
                state["last_our_message"] = True
            state["last_action_time"] = current_time
            state["last_text"] = last_text

        else:
            print(f"   ⏳ Ждем ответа клиента... (Всего смс: {count})")

    else:
        # Если последнее сообщение от БОТА (или МЕНЕДЖЕРА)
        time_diff = current_time - state["last_action_time"]

        # Активация таймера, если статус был NEW
        if state["status"] == STATUS_NEW:
            state["status"] = STATUS_ACTIVE
            if state["last_action_time"] == 0:
                state["last_action_time"] = current_time

        if state["status"] == STATUS_WAIT_3_MIN:
            if time_diff >= cfg.TIME_3_MIN:
                print("   ⏰ Таймер 3 мин сработал. Пишем уточнение.")
                await type_and_send(page, msg.MSG_CATALOG_FOLLOWUP)
                state["status"] = STATUS_ACTIVE
                state["last_action_time"] = current_time
                state["last_our_message"] = True
            else:
                print(f"   ⏳ Ждем 3 мин (осталось {int(cfg.TIME_3_MIN - time_diff)}с)")

        elif state["status"] == STATUS_ACTIVE:
            level = state["reminder_level"]

            # Напоминалки 1 час
            if level < 3:
                if time_diff >= cfg.TIME_1_HOUR:
                    print(f"   ⏰ Напоминание №{level + 1}")
                    await type_and_send(page, msg.REMINDERS_SHORT[level])
                    state["reminder_level"] += 1
                    state["last_action_time"] = current_time
                    state["last_our_message"] = True


            # Напоминалка 24 часа
            elif level == 3:
                if time_diff >= cfg.TIME_24_HOURS:
                    print("   ⏰ Напоминание 24ч")
                    await type_and_send(page, msg.MSG_REMINDER_24)
                    state["reminder_level"] += 1
                    state["last_action_time"] = current_time
                    state["last_our_message"] = True


            # Напоминалка 48 часов
            elif level == 4:
                if time_diff >= cfg.TIME_48_HOURS:
                    print("   ⏰ Напоминание 48ч")
                    await type_and_send(page, msg.MSG_REMINDER_48)
                    state["reminder_level"] += 1
                    state["last_action_time"] = current_time
                    state["status"] = STATUS_STOPPED
                    state["last_our_message"] = True

            state["last_text"] = last_text

async def run():
    print("🚀 Запуск бота...")
    db = dbase.load_db()

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=[
                    '--disable-dev-shm-usage',  # Использовать /tmp вместо /dev/shm
                    '--disable-gpu',
                    '--disable-setuid-sandbox',
                    '--no-sandbox',
                    '--disable-extensions',
                    '--disable-accelerated-2d-canvas',
                    '--disable-accelerated-jpeg-decoding',
                    '--disable-accelerated-mjpeg-decode',
                    '--disable-accelerated-video-decode',
                    '--disable-background-timer-throttling',
                    '--disable-backgrounding-occluded-windows',
                    '--disable-breakpad',  # Отключить краш-репорты
                    '--disable-component-extensions-with-background-pages',
                    '--disable-features=TranslateUI,BlinkGenPropertyTrees,AutofillServerCommunication',
                    '--disable-ipc-flooding-protection',
                    '--disable-renderer-backgrounding',
                    '--enable-features=NetworkService,NetworkServiceInProcess',
                    '--force-color-profile=srgb',
                    '--hide-scrollbars',
                    '--metrics-recording-only',
                    '--mute-audio',
                    '--js-flags="--max-old-space-size=512"',  # Ограничить память JS
                ]
            )
        try:
            # Загружаем сразу всё состояние из state.json
            context = await browser.new_context(
                storage_state=cfg.STATE_FILE,
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        except Exception as e:
            print(f"❌ Ошибка загрузки state.json: {e}\nЗапустите login.py!")
            return


        page = await context.new_page()

        while True:
            print("🔄 Переход в мессенджер...")
            await page.goto(cfg.AVITO_MESSENGER_URL, timeout=150000)
            # await page.wait_for_timeout(100000000)
            try:
                try:
                    await page.wait_for_selector("div[data-marker*='channels/channel']", timeout=150000)
                except:
                    print("⚠️ Список чатов не грузится. Обновляем страницу...")
                    await page.goto(cfg.AVITO_MESSENGER_URL, timeout=150000)
                    await page.reload()
                    continue

                # 3. Получаем актуальный список
                total_chats = await page.locator("div[data-marker*='channels/channel']").count()
                chats_to_check = min(total_chats, 15)

                print(f"Активных диалогов: {chats_to_check}")

                for i in range(chats_to_check):
                    print(f"👉 Обработка диалога {i + 1} из {chats_to_check}...")


                    await page.goto(cfg.AVITO_MESSENGER_URL, timeout=150000)
                    await page.wait_for_selector("div[data-marker*='channels/channel']", timeout=150000)
                    # # Ищем заново, чтобы избежать ошибки скролла
                    current_chats = page.locator("div[data-marker*='channels/channel']")

                    chat_element = current_chats.nth(i)

                    # === ПРОВЕРКА ПОДДЕРЖКИ (БЕЗОПАСНАЯ) ===
                    try:
                        # Берем весь текст превью чата
                        card_text = (await chat_element.inner_text()).lower()

                        # Если это явная поддержка или Avito
                        if "support" in card_text or "поддержк" in card_text or "avito" in card_text:
                            # Доп проверка: если имя (первая строка) содержит стоп-слова
                            lines = card_text.split('\n')
                            if len(lines) > 0 and any(x in lines[0] for x in ["avito", "авито", "support", "поддержк"]):
                                print(f"   🚫 Пропуск (Поддержка): {lines[0]}")
                                continue
                    except Exception as e:
                        print(f"   ⚠️ Ошибка проверки превью: {e}")
                    # =======================================
                    await asyncio.sleep(4)
                    await process_chat(page, chat_element, db)
                    dbase.save_db(db)

                    # Небольшая пауза между чатами
                    await asyncio.sleep(1)

                pause = random.randint(25, 40)
                print(f"💤 Пауза {pause} сек...")
                await context.storage_state(path=cfg.STATE_FILE)
                await asyncio.sleep(pause)

            except Exception as e:
                print(f"⚠️ ГЛОБАЛЬНАЯ ОШИБКА: {e}")
                print("♻️ Перезагрузка страницы через 10 сек...")
                await asyncio.sleep(10)
                try:
                    await page.goto(cfg.AVITO_MESSENGER_URL, timeout=150000)
                except:
                    print("❌ Не удалось перезагрузить страницу.")


if __name__ == "__main__":
    asyncio.run(run())