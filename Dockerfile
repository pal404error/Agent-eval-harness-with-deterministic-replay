# ReplayBench v1.0 — agent eval harness with deterministic replay
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY agents ./agents
COPY datasets ./datasets
COPY judges ./judges
RUN pip install --no-cache-dir -e .[dev]
ENTRYPOINT ["replaybench"]
CMD ["--help"]
