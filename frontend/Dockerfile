FROM python:3.13.5-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /frontend

COPY frontend /frontend

EXPOSE 3000

CMD ["python", "server.py"]
