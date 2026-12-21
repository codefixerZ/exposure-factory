FROM python:3.12-alpine

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    DATA_DIR=/app/data
RUN mkdir -p /app/data

COPY app.py http_api.py core.py graph.py planner.py versions.py dashboard.html ./

EXPOSE 8080
CMD ["python", "-u", "app.py"]
