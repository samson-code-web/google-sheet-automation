FROM python:3.14.8-slim-bookworm

ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py groq_agent.py test_main.py test_groq_agent.py ./

RUN addgroup --gid 1000 appgroup && adduser --uid 1000 --ingroup appgroup \
    --disabled-password --gecos "" --no-create-home user \
    && chown -R user:appgroup /app

USER user

CMD ["sh", "-c", "python -m pytest -q && exec python main.py"]
