"""Telegram bot: send a link, get the track added to the music library.

Only users listed in ALLOWED_USER_IDS are served (send /id to learn yours).
"""
import asyncio, os, re
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters
import yt_dlp

ALLOWED = {int(x) for x in os.environ.get("ALLOWED_USER_IDS", "").replace(" ", "").split(",") if x}
OUT = os.environ.get("MUSIC_DIR", "/music/YouTube")
URL = re.compile(r"https?://\S+")

def download(url: str) -> list[str]:
    opts = {
        "format": "bestaudio/best",
        "outtmpl": f"{OUT}/%(artist,uploader)s/%(title)s.%(ext)s",
        "noplaylist": False,
        "quiet": True,
        "writethumbnail": True,
        "postprocessors": [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "0"},
            {"key": "FFmpegMetadata", "add_metadata": True},
            {"key": "EmbedThumbnail"},
        ],
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        entries = info.get("entries") or [info]
        return [e.get("title", "?") for e in entries if e]

async def ident(update: Update, _: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Your id: {update.effective_user.id}")

async def on_message(update: Update, _: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ALLOWED:
        return
    urls = URL.findall(update.message.text or "")
    if not urls:
        await update.message.reply_text("Send me a link.")
        return
    for url in urls:
        msg = await update.message.reply_text("Downloading…")
        try:
            titles = await asyncio.to_thread(download, url)
            await msg.edit_text("Added to the library:\n" + "\n".join(f"• {t}" for t in titles))
        except Exception as e:  # report and keep running
            await msg.edit_text(f"Failed: {e}")

def main():
    app = Application.builder().token(os.environ["TELEGRAM_BOT_TOKEN"]).build()
    app.add_handler(CommandHandler("id", ident))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    app.run_polling()

if __name__ == "__main__":
    main()
