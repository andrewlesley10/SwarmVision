# One image for every SwarmVision process: setup and the hospital nodes.
FROM python:3.11-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential git \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir uv

WORKDIR /app
COPY requirements.txt requirements-overrides.txt ./
RUN uv pip install --system -r requirements.txt --override requirements-overrides.txt

COPY brownie-config.yaml ./
COPY contracts contracts
# Fetch the contract dependency and compile now, so containers need no network for it.
RUN brownie pm install OpenZeppelin/openzeppelin-contracts@3.4.0 && brownie compile
COPY swarmvision swarmvision
COPY scripts scripts
COPY backend backend
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["/entrypoint.sh"]
