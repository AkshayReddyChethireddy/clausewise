# Build the React UI, then serve it and the API from one FastAPI process.
FROM node:22-alpine AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./backend/
COPY --from=ui /ui/dist ./frontend/dist
RUN useradd --system --uid 10001 app && mkdir -p /data && chown app /data
USER 10001
ENV CLAUSEWISE_DB=/data/clausewise.db CLAUSEWISE_FRONTEND=/app/frontend/dist
WORKDIR /app/backend
EXPOSE 8000
CMD ["uvicorn", "clausewise.api:app", "--host", "0.0.0.0", "--port", "8000"]
