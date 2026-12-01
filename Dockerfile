FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .

# Cloud Run sets $PORT; Streamlit must listen on it and on all interfaces.
CMD streamlit run app.py --server.port=${PORT} --server.address=0.0.0.0 --server.headless=true
