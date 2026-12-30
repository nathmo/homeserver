FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir "python-telegram-bot==22.*" "yt-dlp==2026.11.23" mutagen
COPY bot.py /app/bot.py
ENV HOME=/tmp
CMD ["python", "/app/bot.py"]
