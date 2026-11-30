# StockAI backend image — one build serves BOTH deployment roles:
#   API:    uvicorn backend.main:app       (WORKER_ENABLED/SCHEDULER_ENABLED=false)
#   Worker: python -m backend.workers      (training + cron loops)
#
# Build context is the REPO ROOT (the image needs ForecastingCore too):
#   docker build -f backend/Dockerfile .
#
# One shared image on purpose: the API imports forecasting_core widely (data
# profiler, optimizer, scenarios), so a slim API-only image would need a
# hand-curated dependency subset that drifts. Disk is cheap; drift is not.

FROM python:3.12-slim

# libgomp1: OpenMP runtime the LightGBM/XGBoost wheels link against.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Heavy, rarely-changing scientific deps first — this layer survives ordinary
# code changes. Versions track ForecastingCore/setup.py install_requires.
RUN pip install --no-cache-dir \
    "pandas>=1.5" "numpy>=1.23" "scikit-learn>=1.1" "lightgbm>=3.3" \
    "xgboost>=1.7" "prophet>=1.1" "statsmodels>=0.13" "scipy>=1.9" \
    "holidays>=0.20" "tensorflow-cpu>=2.16"

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

# SQL Server data sources go through pyodbc, which needs unixODBC and Microsoft's
# ODBC driver. Without them pyodbc cannot even be imported (libodbc.so.2), and
# every SQL Server connection in production failed with "driver missing" (found
# by the production QA of 2026-11-29). The repository follows the base image's
# Debian release. ACCEPT_EULA: msodbcsql18 is installed under Microsoft's licence.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates \
    && . /etc/os-release \
    && curl -fsSL -o /tmp/packages-microsoft-prod.deb \
       "https://packages.microsoft.com/config/debian/${VERSION_ID}/packages-microsoft-prod.deb" \
    && dpkg -i /tmp/packages-microsoft-prod.deb && rm /tmp/packages-microsoft-prod.deb \
    && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 unixodbc \
    && rm -rf /var/lib/apt/lists/*

# --no-deps: its dependencies ARE the pinned layer above.
COPY ForecastingCore /app/ForecastingCore
RUN pip install --no-cache-dir --no-deps /app/ForecastingCore

COPY backend /app/backend

# Non-root; /app/storage is the datasets/artifacts volume mount point shared
# with the worker container.
RUN useradd --create-home faro \
    && mkdir -p /app/storage \
    && chown -R faro:faro /app
USER faro

ENV PYTHONUNBUFFERED=1 \
    STORAGE_PATH=/app/storage

EXPOSE 8010

# Single process by default: with the in-process worker enabled (all-in-one
# mode), multiple uvicorn workers would run the cron loops once EACH.
# --no-access-log: uvicorn's access line carries the raw path and query (supplier
# portal tokens, signed PDF links); the app's request logger already records
# every request, by route template.
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8010", "--no-access-log"]
