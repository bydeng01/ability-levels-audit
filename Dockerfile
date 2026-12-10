# Offline environment: Python 3.12.8 (protocol/decisions-log.md) and the pinned
# requirements.txt. No API key and no provider calls; the paid run is not
# available in the container.
#
#   docker build -t ability-levels-audit .
#   docker run --rm ability-levels-audit                              # offline tests
#   docker run --rm ability-levels-audit python analysis/analyze.py   # analysis
FROM python:3.12.8-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MPLBACKEND=Agg

WORKDIR /study

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "-m", "pytest", "tests/", "-q"]
