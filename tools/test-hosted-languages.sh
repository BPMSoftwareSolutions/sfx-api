#!/bin/sh
# Run the language probes and the crossing inside the image with an isolated estate fixture.
set -eu
image=${1:?expected image tag}
sda=$(cd "${2:?expected SDA checkout}" && pwd)
native=$(cd "${3:?expected published Linux x64 Tests directory}" && pwd)
checks=$(cd "$(dirname "$0")/tests" && pwd)
fixture="$sda/conformance/declared-read-port/host-provider-bindings-in-delivery.v1.json"
telemetry="$sda/conformance/corpus/kernel/observation-filter.v1.json"
vector="$sda/conformance/execution-graph/fixtures/graph-execution-null-entering-input.sources.json"
exec "${CONTAINER_ENGINE:-docker}" run --rm --network=none --entrypoint python3 \
    -v "$checks:/checks:ro" -v "$native:/native:ro" -v "$fixture:/fixture.json:ro" \
    -v "$telemetry:/telemetry.json:ro" -v "$vector:/null-entering-input.json:ro" \
    "$image" -B /checks/local_language_cases.py /fixture.json /native/Tests /telemetry.json /null-entering-input.json
