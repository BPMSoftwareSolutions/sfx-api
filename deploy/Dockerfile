FROM node:22-bookworm-slim AS node
FROM python:3.12-slim-bookworm
COPY --from=node /usr/local/bin/node /usr/local/bin/node
RUN apt-get update \
 && apt-get install -y --no-install-recommends gnome-keyring libsecret-tools dbus dbus-x11 ca-certificates libicu72 libssl3 libgssapi-krb5-2 util-linux curl unixodbc \
 && curl -fsSLo /tmp/msprod.deb https://packages.microsoft.com/config/debian/12/packages-microsoft-prod.deb \
 && dpkg -i /tmp/msprod.deb && rm /tmp/msprod.deb \
 && apt-get update && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --uid 1000 sjones \
 && mkdir -p /opt/sfx \
 && chown sjones:sjones /opt/sfx
ADD --chown=sjones:sjones kernel-*.tar /opt/sfx/kernel/
COPY --chown=sjones:sjones boot/ /opt/sfx/kernel/
COPY --chown=sjones:sjones providers/host-provider-authority*.json /opt/sfx/providers/
COPY --chown=sjones:sjones providers/hosted/ /opt/sfx/providers/hosted/
COPY --chown=sjones:sjones providers/content/ /opt/sfx/providers/content/
RUN python3 -m pip install --no-cache-dir --no-deps --target /opt/sfx/providers/content/python -r /opt/sfx/providers/content/requirements.txt
COPY --chown=sjones:sjones contracts/ /opt/sfx/contracts/
RUN python3 -m pip install --no-cache-dir --no-deps --target /opt/sfx/providers/schema-python -r /opt/sfx/providers/hosted/requirements.txt
COPY --chown=sjones:sjones authorities/host-bundle/ /opt/sfx/authorities/host-bundle/
COPY --chown=sjones:sjones host/ /opt/sfx/host/
COPY --chown=sjones:sjones sfx-api.config.json start.sh /opt/sfx/
RUN chmod 0755 /opt/sfx/start.sh /opt/sfx/kernel/*/KernelEntry
WORKDIR /opt/sfx
EXPOSE 8787
# start.sh begins as root to establish the runtime user's directory on the mounted /home, then drops to sjones.
ENTRYPOINT ["/opt/sfx/start.sh"]
