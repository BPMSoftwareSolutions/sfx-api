# Forward release of the kernel that keeps declared shapes past the invocation budget
# (features/read-observation-telemetry-authority.feature), over the exact deployed image; no host, provider or bundle
# change. The kernel is SDA 9b1eff96 (release/29355da-invocation-budget-exempt): the deployed kernel's revision,
# 29355da, plus the C# observation filter of fix/return-past-budget.
# Build context: tools/repoint_kernel.py and the linux-x64 install under kernel/<KERNEL_DIGEST>/.
ARG BASE_IMAGE
FROM ${BASE_IMAGE}
ARG BASE_KERNEL_DIGEST
ARG KERNEL_DIGEST
USER root
COPY --chown=sjones:sjones kernel/${KERNEL_DIGEST}/ /opt/sfx/kernel/${KERNEL_DIGEST}/
COPY tools/repoint_kernel.py /tmp/repoint_kernel.py
RUN printf '%s' "$KERNEL_DIGEST" | grep -Eq '^[0-9a-f]{64}$' \
    && python3 /tmp/repoint_kernel.py --root /opt/sfx --from "$BASE_KERNEL_DIGEST" --to "$KERNEL_DIGEST" \
    && chown sjones:sjones /opt/sfx/sfx-api.config.json /opt/sfx/kernel/${KERNEL_DIGEST}/kernel-host.json \
    && chmod 0755 /opt/sfx/kernel/${KERNEL_DIGEST}/KernelEntry \
    && rm /tmp/repoint_kernel.py
