# One image, two roles: gateway.py (default) and runner.py (command set in deploy/openshift.yaml)
FROM REPLACE-registry/python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
# Closed network: add --index-url of the internal PyPI mirror
RUN pip install --no-cache-dir -r requirements.txt
COPY gateway.py runner.py guest.py ./
CMD ["python", "gateway.py"]
