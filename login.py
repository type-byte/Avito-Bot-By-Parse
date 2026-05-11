import asyncio
import json
from playwright.async_api import async_playwright


async def login_and_save_state():
    """Отдельная функция для авторизации и сохранения состояния"""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()

        print("🔐 Открываем страницу авторизации...")
        await page.goto("https://www.avito.ru")

        print("👉 Войдите в аккаунт вручную в открывшемся окне")
        print("⏳ После входа нажмите Enter в этой консоли...")
        input()

        # Сохраняем состояние
        storage = await context.storage_state()

        # Сохраняем в основной файл
        with open("state.json", "w") as f:
            json.dump(storage, f, indent=2)

        # Сохраняем резервную копию
        with open("state.json.backup", "w") as f:
            json.dump(storage, f)

        # Сохраняем отдельно куки
        cookies = await context.cookies()
        with open("cookies.json", "w") as f:
            json.dump(cookies, f, indent=2)

        print("✅ Состояние сохранено!")
        await browser.close()


if __name__ == "__main__":
    asyncio.run(login_and_save_state())