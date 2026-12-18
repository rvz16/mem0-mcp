FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir "fastmcp>=2.10" "mem0ai>=0.1.100"

COPY server.py .

EXPOSE 8081
CMD ["python", "server.py"]
