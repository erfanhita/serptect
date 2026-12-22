FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SERPTECT_DEFAULT_LANG=en \
    SERPTECT_HOME=/app/workspace

WORKDIR /app

# Install lightweight system deps for lxml/cryptography/pillow
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libffi-dev libssl-dev libxml2-dev libxslt1-dev zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md LICENSE requirements.txt ./
COPY core ./core
COPY scripts ./scripts
COPY skills ./skills
COPY tenants/_template ./tenants/_template
COPY run_project.py run_web.py ./

RUN pip install --no-cache-dir -e ".[crawler,analytics]" \
    && mkdir -p /app/workspace/data /app/workspace/tenants \
    && cp -r tenants/_template /app/workspace/tenants/_template \
    && python run_project.py --demo

EXPOSE 8000

CMD ["python", "run_web.py", "--host", "0.0.0.0", "--port", "8000"]
