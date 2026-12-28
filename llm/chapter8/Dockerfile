FROM python:3.14-slim

RUN apt-get update && apt-get install -y curl

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN useradd -m app

COPY main.py auth.py database.py models.py ./
COPY assistant.py tools.py docs.py cache.py limits.py llm.py llm_settings.py llm_demo.py ./

USER app

CMD ["fastapi", "run", "main.py", "--port", "8000"]
