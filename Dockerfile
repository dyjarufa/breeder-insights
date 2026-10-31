FROM python:3.14-slim

ENV HOME=/tmp PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py ./
COPY .streamlit .streamlit
COPY agent agent
COPY pipeline pipeline
RUN install -d -o 1000 -g 1000 data logs
COPY data/trials.csv data/trials.csv

USER 1000
EXPOSE 8501
HEALTHCHECK --start-period=15m CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8501/_stcore/health')"
# The first start builds the tables, in a few minutes. A volume on /app/data keeps them.
CMD ["sh", "-c", "[ -f data/breeder.duckdb ] || python -m pipeline.run || exit 1; exec streamlit run app.py --server.address=0.0.0.0 --server.port=8501 --server.headless=true"]
