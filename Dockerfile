FROM python:3.14-slim

ENV HOME=/tmp PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# The pipeline runs before the build. Raw maps stay out, the app only reads the database.
COPY app.py pytest.ini ./
COPY .streamlit .streamlit
COPY agent agent
COPY pipeline pipeline
COPY data/breeder.duckdb data/breeder.duckdb

USER 1000
EXPOSE 8501
HEALTHCHECK CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8501/_stcore/health')"
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
