FROM node:22-bookworm-slim AS node
# SDA's Java kernel targets Java 17.
FROM eclipse-temurin:17-jre AS java
# The host's Java estate-read provider (providers/hosted/java), compiled against the staged Java kernel's own classes.
FROM eclipse-temurin:17-jdk AS javaproviders
ADD kernel-java.tar /opt/sfx/kernel/
COPY kernel-java.classpath /kernel-java.classpath
COPY providers/hosted/java/src/ /src/
RUN find /src -name '*.java' > /sources && javac --release 17 -encoding UTF-8 -cp "$(cat /kernel-java.classpath)" -d /classes @/sources
# The resolver opens one provider assembly. Its manifest locates the pinned Brotli jars beside it.
WORKDIR /brotli
RUN for artifact in brotli4j service native-linux-x86_64; do \
      curl -fsSLO "https://repo.maven.apache.org/maven2/com/aayushatharva/brotli4j/$artifact/1.24.0/$artifact-1.24.0.jar" || exit 1; \
    done \
 && printf '%s\n' \
      'cd0ac4425d2c8449723c93d66ec4379faf1093eb6609ede83e49947f90a772e8  brotli4j-1.24.0.jar' \
      '2fee8a977d617c4904f3260eca8a294927ec5364026478f82014484e96e8bfa5  service-1.24.0.jar' \
      '49e5c5bcefb2d4247d3a2859d15ae90086b4c4089e08f2a560b8ac011e61ab06  native-linux-x86_64-1.24.0.jar' | sha256sum -c - \
 && echo 'Class-Path: brotli4j-1.24.0.jar service-1.24.0.jar native-linux-x86_64-1.24.0.jar' > /tmp/trace-manifest \
 && jar --create --file trace-encoder.jar --manifest /tmp/trace-manifest -C /classes sfx/hosted/json
# The Java programs of sfx-identity-login derive Argon2id with BouncyCastle, pinned by its SHA-256
# (providers/sfx-identity-login.dependency.json, release.bouncycastle). Their assembly is an empty jar whose manifest
# names BouncyCastle and the host classes (ProgramSql), so one class loader sees both.
WORKDIR /identity
RUN curl -fsSLO https://repo1.maven.org/maven2/org/bouncycastle/bcprov-jdk18on/1.87/bcprov-jdk18on-1.87.jar \
 && echo '12d2d3dd82a9ec15e92ec7c7943ee64f6097c6dc12c07e984f1693b77565b9aa  bcprov-jdk18on-1.87.jar' | sha256sum -c - \
 && echo 'Class-Path: bcprov-jdk18on-1.87.jar ../classes/' > /tmp/identity-manifest \
 && mkdir /tmp/empty && jar --create --file identity-login.jar --manifest /tmp/identity-manifest -C /tmp/empty .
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
COPY --from=javaproviders --chown=sjones:sjones /brotli /opt/sfx/providers/hosted/java/brotli
COPY --from=javaproviders --chown=sjones:sjones /identity /opt/sfx/providers/hosted/java/identity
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
COPY node_modules/ /opt/sfx/node_modules/
RUN cd /opt/sfx && node --input-type=module -e "import validator from 'validator'; import {composeRequest} from 'sfx-flight-foundation'; if (typeof validator.isEmail !== 'function' || typeof composeRequest !== 'function') process.exit(1)"
RUN chmod 0755 /opt/sfx/start.sh /opt/sfx/kernel/*/KernelEntry
WORKDIR /opt/sfx
EXPOSE 8787
# start.sh begins as root to establish the runtime user's directory on the mounted /home, then drops to sjones.
ENTRYPOINT ["/opt/sfx/start.sh"]
