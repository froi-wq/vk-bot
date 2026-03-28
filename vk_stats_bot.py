"""
VK → Telegram Stats Bot
Каждый час отправляет статистику ВКонтакте в Telegram.

Зависимости:
    pip install python-telegram-bot vk-api schedule

Переменные окружения (или заполни прямо здесь):
    TG_TOKEN      — токен Telegram-бота (от @BotFather)
    TG_CHAT_ID    — твой Telegram chat_id (можно узнать у @userinfobot)
    VK_TOKEN      — сервисный ключ доступа ВКонтакте
    VK_GROUP_ID   — числовой ID сообщества (без минуса)
"""

import os
import logging
import schedule
import time
import vk_api
from telegram import Bot
from telegram.constants import ParseMode
from datetime import datetime, timedelta

# ──────────────────────────────────────────────
# ⚙️  НАСТРОЙКИ — заполни здесь или через env
# ──────────────────────────────────────────────
TG_TOKEN   = os.getenv("TG_TOKEN",   "ВАШ_ТОКЕН_ТЕЛЕГРАМ_БОТА")
TG_CHAT_ID = os.getenv("TG_CHAT_ID", "ВАШ_CHAT_ID")
VK_TOKEN   = os.getenv("VK_TOKEN",   "ВАШ_СЕРВИСНЫЙ_КЛЮЧ_ВК")
VK_GROUP_ID = int(os.getenv("VK_GROUP_ID", "0"))  # числовой ID без минуса

# Сколько последних постов анализировать
POSTS_COUNT = 10

# ──────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)


def get_vk_stats() -> dict:
    """Получает статистику сообщества и последних постов."""
    vk_session = vk_api.VkApi(token=VK_TOKEN)
    vk = vk_session.get_api()

    # — Информация о сообществе (подписчики) —
    group_info = vk.groups.getById(
        group_id=VK_GROUP_ID,
        fields="members_count"
    )[0]
    members_count = group_info.get("members_count", 0)

    # — Статистика сообщества за сегодня —
    today = datetime.now()
    date_from = today.strftime("%Y-%m-%d")
    try:
        stats = vk.stats.get(
            group_id=VK_GROUP_ID,
            date_from=date_from,
            date_to=date_from,
        )
        day_stat = stats[0] if stats else {}
        visitors  = day_stat.get("visitors", {}).get("count", 0)
        views     = day_stat.get("views",    {}).get("count", 0)
    except Exception as e:
        log.warning(f"Не удалось получить stats.get: {e}")
        visitors, views = 0, 0

    # — Последние посты —
    wall = vk.wall.get(
        owner_id=-VK_GROUP_ID,
        count=POSTS_COUNT,
        filter="owner",
    )
    posts = wall.get("items", [])

    total_likes    = sum(p.get("likes",    {}).get("count", 0) for p in posts)
    total_comments = sum(p.get("comments", {}).get("count", 0) for p in posts)
    total_reposts  = sum(p.get("reposts",  {}).get("count", 0) for p in posts)
    total_views    = sum(p.get("views",    {}).get("count", 0) for p in posts)

    # Топ-3 поста по просмотрам
    top_posts = sorted(posts, key=lambda p: p.get("views", {}).get("count", 0), reverse=True)[:3]

    return {
        "members_count": members_count,
        "visitors":      visitors,
        "page_views":    views,
        "posts_count":   len(posts),
        "total_likes":   total_likes,
        "total_comments": total_comments,
        "total_reposts": total_reposts,
        "total_views":   total_views,
        "top_posts":     top_posts,
        "group_screen_name": group_info.get("screen_name", ""),
    }


def build_message(stats: dict) -> str:
    """Форматирует сообщение для Telegram."""
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    group_url = f"https://vk.com/{stats['group_screen_name']}" if stats['group_screen_name'] else ""

    lines = [
        f"📊 *Статистика ВКонтакте* — {now}",
        f"[{group_url}]({group_url})" if group_url else "",
        "",
        f"👥 Подписчики:   *{stats['members_count']:,}*",
        f"👁 Просмотры страницы (сегодня):  *{stats['page_views']:,}*",
        f"🚶 Уникальные посетители (сегодня): *{stats['visitors']:,}*",
        "",
        f"📝 Последние {stats['posts_count']} постов:",
        f"   ❤️  Лайков:      *{stats['total_likes']:,}*",
        f"   💬  Комментариев: *{stats['total_comments']:,}*",
        f"   🔁  Репостов:    *{stats['total_reposts']:,}*",
        f"   👁  Просмотров:  *{stats['total_views']:,}*",
    ]

    if stats["top_posts"]:
        lines += ["", "🏆 *Топ-3 поста по просмотрам:*"]
        for i, post in enumerate(stats["top_posts"], 1):
            post_views    = post.get("views",    {}).get("count", 0)
            post_likes    = post.get("likes",    {}).get("count", 0)
            post_comments = post.get("comments", {}).get("count", 0)
            post_id       = post.get("id", "")
            owner_id      = post.get("owner_id", f"-{VK_GROUP_ID}")
            post_url      = f"https://vk.com/wall{owner_id}_{post_id}"

            # Краткий текст поста
            text = post.get("text", "")
            preview = (text[:60] + "…") if len(text) > 60 else text or "—"

            lines.append(
                f"\n{i}\\. [{preview}]({post_url})\n"
                f"   👁 {post_views:,}  ❤️ {post_likes:,}  💬 {post_comments:,}"
            )

    return "\n".join(l for l in lines if l is not None)


async def send_stats():
    """Собирает статистику и отправляет в Telegram."""
    log.info("Сбор статистики…")
    try:
        stats = get_vk_stats()
        message = build_message(stats)
        bot = Bot(token=TG_TOKEN)
        await bot.send_message(
            chat_id=TG_CHAT_ID,
            text=message,
            parse_mode=ParseMode.MARKDOWN_V2,
            disable_web_page_preview=True,
        )
        log.info("Статистика отправлена.")
    except Exception as e:
        log.error(f"Ошибка: {e}", exc_info=True)
        # Отправляем уведомление об ошибке
        try:
            bot = Bot(token=TG_TOKEN)
            await bot.send_message(
                chat_id=TG_CHAT_ID,
                text=f"⚠️ Ошибка при сборе статистики:\n`{e}`",
                parse_mode=ParseMode.MARKDOWN_V2,
            )
        except Exception:
            pass


def run_scheduler():
    """Запускает задачу по расписанию каждый час."""
    import asyncio

    async def job():
        await send_stats()

    def sync_job():
        asyncio.run(job())

    # Первый запуск сразу при старте
    sync_job()

    # Затем каждый час
    schedule.every(1).hours.do(sync_job)
    log.info("Бот запущен. Статистика будет приходить каждый час.")

    while True:
        schedule.run_pending()
        time.sleep(30)


if __name__ == "__main__":
    run_scheduler()
