import asyncio
import json
from playwright.async_api import async_playwright


async def debug():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context()

        # Загружаем куки (если есть) или даем время войти
        try:
            with open("cookies.json", "r") as f:
                await context.add_cookies(json.load(f))
        except:
            pass

        page = await context.new_page()
        await page.goto("https://www.avito.ru/profile/messenger")

        print("❗️ Если не вошли - войдите вручную за 30 сек!")
        await asyncio.sleep(5)

        print("\n--- ИЩЕМ ЧАТЫ ---")
        # Ищем все элементы с data-marker, похожие на чаты
        # Обычно это div внутри списка
        markers = await page.locator("div[data-marker]").evaluate_all(
            "els => els.map(e => e.getAttribute('data-marker'))"
        )

        # Фильтруем уникальные и выводим те, что встречаются часто (списки)
        from collections import Counter
        print("Топ маркеров на странице:", Counter(markers).most_common(10))

        print("\n--- ОТКРЫВАЕМ ПЕРВЫЙ ЧАТ (если найдем) ---")
        # Пробуем кликнуть по самому частому кандидату
        try:
            # Эвристика: маркеры чатов часто содержат channel, item, chat
            possible_chats = [m for m in markers if "channel" in m or "chat" in m or "item" in m]
            if possible_chats:
                target = possible_chats[0]
                print(f"Пробую кликнуть по: {target}")
                await page.click(f"div[data-marker='{target}']")
                await asyncio.sleep(2)

                print("--- ИЩЕМ СООБЩЕНИЯ ---")
                msg_markers = await page.locator("div[data-marker]").evaluate_all(
                    "els => els.map(e => e.getAttribute('data-marker'))"
                )
                print("Маркеры внутри чата:", Counter(msg_markers).most_common(10))
            else:
                print("Не нашел очевидных чатов.")
        except Exception as e:
            print(f"Ошибка при клике: {e}")

        await browser.close()


asyncio.run(debug())