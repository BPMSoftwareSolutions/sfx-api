# Forward release of list-retained-runs over the exact deployed image; no provider or kernel rebuild.
# Build context: tools/bundle_retained_run_list.py and sej/list-retained-runs.sej.json.
ARG BASE_IMAGE
FROM ${BASE_IMAGE}
USER root
COPY tools/bundle_retained_run_list.py /tmp/bundle_retained_run_list.py
COPY sej/list-retained-runs.sej.json /tmp/list-retained-runs.sej.json
RUN python3 /tmp/bundle_retained_run_list.py --root /opt/sfx --sej /tmp/list-retained-runs.sej.json \
    && rm /tmp/bundle_retained_run_list.py /tmp/list-retained-runs.sej.json
