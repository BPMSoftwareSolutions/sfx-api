ARG BASE=us-east4-docker.pkg.dev/sidefx-514513/sfx-api/sfx-api@sha256:2392a7ebc80e91ec262e1146f773a6e4afcdff1a9feb0d5081606255de45e10a
FROM ${BASE}
COPY multilingual.py /tmp/multilingual.py
COPY profile.py /tmp/gke-profile.py
RUN python3 /tmp/gke-profile.py host
