# TripMates container for Google Cloud Run.
# Stage 1 builds the React app; stage 2 runs Flask (with gunicorn), which
# serves both the API and the built React files from one URL.

FROM node:24-slim AS client
WORKDIR /client
COPY client/package.json client/package-lock.json ./
RUN npm ci
COPY client/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/server
COPY server/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY server/app.py server/models.py ./
COPY --from=client /client/dist /app/client/dist

# Cloud Run sets PORT (8080 by default).
CMD exec gunicorn --bind :${PORT:-8080} --workers 1 --threads 8 --timeout 60 app:app
