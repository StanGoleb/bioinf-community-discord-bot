# One image per bot: docker build --build-arg BOT=bdellovibrio -t ... .
FROM python:3.12-slim

ARG BOT
LABEL org.opencontainers.image.source=https://github.com/StanGoleb/bioinf-community-discord-bot
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 BOT=${BOT} DATA_DIR=/data

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY common ./common
COPY bots/__init__.py ./bots/__init__.py
COPY bots/${BOT} ./bots/${BOT}

RUN useradd --uid 1000 bot && mkdir /data && chown bot /data
USER bot
VOLUME /data

CMD python -m bots.${BOT}.main
