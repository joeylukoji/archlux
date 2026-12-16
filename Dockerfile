# Reproducibility artefact (paper/ARTIFACT.md, REPRODUCING.md).
#
#   docker build -t archlux .
#   docker run --rm archlux                  # make check-results: synthetic figures vs results/SHA256SUMS
#   docker run --rm archlux make paper       # every table of the paper that needs no restricted corpus
#
# The environment is the locked one of results/ (requirements-lock.txt, CPython 3.13,
# Linux x86_64). The corpus benches (B6-B9) need data that cannot be redistributed:
# mount it and run `make results-corpus` (see docs/formulas/benchmark.md, "Reproduce").
FROM python:3.13-slim

# The slim image has no `make`; the commands of the artefact are Makefile targets.
RUN apt-get update \
    && apt-get install -y --no-install-recommends make \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /archlux
COPY requirements-lock.txt .
RUN pip install --no-cache-dir -r requirements-lock.txt
COPY . .
RUN pip install --no-cache-dir --no-deps -e .

CMD ["make", "check-results"]
