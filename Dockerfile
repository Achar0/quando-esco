FROM python:3.13-slim
# Standard library only: nothing to install
WORKDIR /app
COPY quando_esco ./quando_esco
ENV DATA_DIR=/data PYTHONDONTWRITEBYTECODE=1
USER 1000:10
CMD ["python", "-u", "-m", "quando_esco"]
