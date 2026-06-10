FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Data directory — mount a persistent volume here in production
RUN mkdir -p data/photos

ENV PYTHONUNBUFFERED=1

CMD ["python", "-m", "bot.main"]
