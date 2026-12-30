FROM python:3.12-slim
WORKDIR /app

# Copied first so changing the code doesn't reinstall every package.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
USER nobody
EXPOSE 8000

# The proxy options pass on each visitor's real address, which rate limiting needs.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
