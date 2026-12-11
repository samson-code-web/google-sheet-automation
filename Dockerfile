FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .

RUN addgroup --system appgroup && adduser --system --ingroup appgroup user \
    && chown -R user:appgroup /app

USER user

CMD ["python", "main.py"]