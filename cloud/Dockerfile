FROM qdrant/qdrant:v1.20.3 AS engine
FROM python:3.12-slim-trixie
RUN apt-get update && apt-get install -y --no-install-recommends libunwind8 && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 NUMBA_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 QDRANT__SERVICE__HOST=127.0.0.1 QDRANT__SERVICE__HTTP_PORT=6394 QDRANT__SERVICE__GRPC_PORT=6395 QDRANT__TELEMETRY_DISABLED=true QDRANT__LOG_LEVEL=WARN
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt
COPY --from=engine /qdrant/qdrant /usr/local/bin/qdrant
COPY --from=engine /qdrant/config ./config
COPY atlas.py cities.py serve.sh ./
COPY data/ ./data/
ENV RUNLINE_DTYPE=float32
RUN bash serve.sh build
COPY route.py app.py production.py ./
RUN mkdir web
EXPOSE 8080
CMD ["bash", "serve.sh"]
