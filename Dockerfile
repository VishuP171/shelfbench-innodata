FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.lock.txt .
RUN pip install --no-cache-dir -r requirements.lock.txt
COPY shelfbench ./shelfbench
COPY fonts ./fonts
COPY tests ./tests
ENTRYPOINT ["python", "-m", "shelfbench", "--data", "/app/output"]
CMD ["demo"]
