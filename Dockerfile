FROM node:24-slim AS ui
WORKDIR /ui
COPY package*.json ./
RUN npm ci
COPY index.html vite.config.ts tsconfig.json ./
COPY frontend frontend
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
COPY --from=ui /ui/dist dist
CMD ["uvicorn","backend.main:app","--host","0.0.0.0","--port","8001","--no-access-log"]
