FROM node:22-bookworm-slim AS node
# SDA's Java kernel targets Java 17.
FROM eclipse-temurin:17-jre AS java
# The host's Java estate-read provider (providers/hosted/java), compiled against the staged Java kernel's own classes.
FROM eclipse-temurin:17-jdk AS javaproviders
ADD kernel-java.tar /opt/sfx/kernel/
COPY kernel-java.classpath /kernel-java.classpath
COPY providers/hosted/java/src/ /src/
RUN find /src -name '*.java' > /sources && javac --release 17 -encoding UTF-8 -cp "$(cat /kernel-java.classpath)" -d /classes @/sources
FROM python:3.12-slim-bookworm
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=java /opt/java/openjdk /opt/java/openjdk
ENV JAVA_HOME=/opt/java/openjdk PATH=/opt/java/openjdk/bin:$PATH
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
COPY --from=javaproviders --chown=sjones:sjones /classes /opt/sfx/providers/hosted/java/classes
# The SQL Server driver the estate-read provider loads (driverPath in providers/sfx-sqlserver-read-provider.json),
# pinned by its SHA-256.
RUN curl -fsSLo /opt/sfx/providers/hosted/java/mssql-jdbc.jar \
    https://repo1.maven.org/maven2/com/microsoft/sqlserver/mssql-jdbc/13.6.2.jre11/mssql-jdbc-13.6.2.jre11.jar \
 && echo '5fbc0a70fe4d1d563d431a41b23f493d68807571f0bb49db0bb1737e83e9161f  /opt/sfx/providers/hosted/java/mssql-jdbc.jar' \
    | sha256sum -c -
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
