FROM golang:1.26-bookworm AS radio
WORKDIR /radio
COPY bridge/ .
RUN CGO_ENABLED=0 go build -o /iris-sony .

FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
RUN npm run check && npm run build

FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=radio /iris-sony /usr/local/bin/iris-sony
COPY bridge/licenses /app/licenses
COPY backend/iris iris
COPY --from=ui /ui/dist /app/frontend/dist
ENV IRIS_DATA=/data PYTHONDONTWRITEBYTECODE=1
USER 1000:1000
EXPOSE 8060
CMD ["python", "-m", "uvicorn", "iris.main:app", "--host", "0.0.0.0", "--port", "8060"]
