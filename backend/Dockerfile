FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libegl1 libgles2
COPY app app
COPY scripts scripts
RUN python -m scripts.setup_model && chmod 644 models/*
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
