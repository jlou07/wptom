FROM python:3.12-slim

# git is needed for the GitHub push step
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src/ src/

RUN pip install --no-cache-dir .

# Configure git identity for commits
RUN git config --global user.email "wptom@bot.local" \
    && git config --global user.name "wptom"

# Azure Web App injects WEBSITES_PORT (default 8000)
ENV PORT=8000
EXPOSE 8000

CMD ["sh", "-c", "wptom serve --host 0.0.0.0 --port ${WEBSITES_PORT:-${PORT:-8000}}"]
