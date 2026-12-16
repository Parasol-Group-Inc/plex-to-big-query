FROM python:3.11-slim

# ── System deps ───────────────────────────────────────────────────────────────
# unixodbc      : ODBC driver manager
# unixodbc-dev  : headers needed by pyodbc
# ksh           : required by the Plex driver installer script (unixpi.ksh)
# i386 libs     : rscshell (bundled in Plex 64-bit driver) is a 32-bit binary
RUN dpkg --add-architecture i386 && \
    apt-get update && \
    apt-get install -y --no-install-recommends \
        unixodbc \
        unixodbc-dev \
        ksh \
        libc6:i386 \
        libncurses6:i386 \
        libstdc++6:i386 && \
    rm -rf /var/lib/apt/lists/*

# ── Plex ODBC driver ──────────────────────────────────────────────────────────
# The driver folder is gitignored — place the extracted Plex Linux driver
# files here before building. Expected layout:
#   driver/
#     lib64/
#       ivoa27.so       ← main driver shared object
#       ddtrc27.so      ← trace library
#     oaodbc64.sh       ← env setup script (not needed at runtime)
#     rscshell          ← 32-bit utility (needs i386 libs above)
COPY driver/ /usr/oaodbc81/
ENV LD_LIBRARY_PATH=/usr/oaodbc81/lib64
# DataDirect reads these directly, independent of unixODBC
ENV ODBCINI=/etc/odbc.ini
ENV ODBCINSTINI=/etc/odbcinst.ini

# ── ODBC config ───────────────────────────────────────────────────────────────
# odbcinst.ini  : registers the driver with unixODBC
# odbc.ini      : defines the Plex DSN (host, port, CompanyCode)
COPY config/odbcinst.ini /etc/odbcinst.ini
COPY config/odbc.ini     /etc/odbc.ini

# ── Python deps ───────────────────────────────────────────────────────────────
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ── App ───────────────────────────────────────────────────────────────────────
WORKDIR /app
COPY main.py .
COPY email_utils.py .
COPY extract_schema_catalog.py .
COPY watchdog.py .
COPY terraform/backup_snapshots.sql .
COPY plex_api_lag.py .
COPY plex_api_releases.py .
COPY label_design_service/*.py label_design_service/
COPY templates/ templates/
# Just the logo, not all of assets/ — that directory also holds the 5,000-row
# sheet exports and the source .webp, none of which belong in the image.
# email_utils.py attaches this inline as cid:voxlogo on every send.
COPY assets/vox-logo.png assets/
COPY catalog/ catalog/
COPY entrypoint.sh /entrypoint.sh
RUN mkdir -p /output && chmod +x /entrypoint.sh

# The commit this image was built from. Cloud Build passes --build-arg
# GIT_SHA=$SHORT_SHA; every run logs it (job_run_log.build), and the batch
# digest names any job still on another image. Declared last so a new SHA
# never invalidates the cached layers above.
ARG GIT_SHA=unknown
ENV GIT_SHA=${GIT_SHA}

ENTRYPOINT ["/entrypoint.sh"]
CMD ["python", "main.py"]