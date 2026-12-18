FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir \
    "mem0ai>=0.1.100" \
    "openai>=1.40" \
    "psycopg2-binary>=2.9" \
    "vecs>=0.4"

COPY mem0_test.py .

CMD ["sleep", "infinity"]
