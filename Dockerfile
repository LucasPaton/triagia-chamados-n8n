FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY triagem ./triagem
RUN pip install --no-cache-dir . && useradd --create-home app && mkdir /data && chown app /data
USER app
ENV DB_PATH=/data/chamados.db
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=3s --retries=10 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/saude')"
CMD ["uvicorn", "triagem.api:app", "--host", "0.0.0.0", "--port", "8000"]
