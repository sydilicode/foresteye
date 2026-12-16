FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
# 演示数据仅在 FORESTRY_SEED_DEMO=true 时写入，生产部署请保持未设置或设为 false。
CMD ["sh", "-c", "alembic upgrade head && if [ \"$FORESTRY_SEED_DEMO\" = \"true\" ]; then python -m app.seed; fi && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]

