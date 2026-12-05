# grokmap MCP server in a container. Build it, then mount the repository you want to inspect:
#   docker build -t grokmap-mcp .
#   docker run -i --rm --user "$(id -u):$(id -g)" -v "$PWD:/repo" grokmap-mcp
# --user runs it as you, so the blame cache it keeps in /repo/.git/grokmap stays yours. The base
# image is pinned by digest (the multi-arch index of python:3.12-slim); Dependabot (docker
# ecosystem) bumps tag and digest together.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && git config --system --add safe.directory /repo \
    && useradd --create-home --uid 10001 grokmap
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir ".[mcp]"
USER grokmap
WORKDIR /repo
ENTRYPOINT ["grokmap-mcp"]
