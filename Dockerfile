FROM python:3.13-slim
WORKDIR /app
# Only the library that reads calendars. The hashes make sure that it's the same code that was tried
COPY requirements.txt .
RUN pip install --no-cache-dir --no-deps --require-hashes -r requirements.txt
COPY quando_esco ./quando_esco
ENV DATA_DIR=/data PYTHONDONTWRITEBYTECODE=1
USER 1000:10
CMD ["python", "-u", "-m", "quando_esco"]
