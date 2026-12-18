FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir \
    "fastmcp>=2.10,<3" \
    "mem0ai>=0.1.100" \
    "openai>=1.40" \
    "cryptography<45" \
    "fastembed>=0.7,<1" \
    "psycopg2-binary>=2.9" \
    "vecs>=0.4"

COPY server.py smoke.py .

EXPOSE 8081
CMD ["python", "server.py"]
