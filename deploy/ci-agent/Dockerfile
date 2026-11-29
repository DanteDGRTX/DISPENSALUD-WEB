# Toolchain sources are fixed in toolchain-lock.json; builds never mount host data.
FROM python@sha256:cc55e4ded9c95f6ce2133b3d096db43f214d280c2a8af65d83e246c8fa7d168c AS python
FROM node@sha256:dc26ae92c9fb15cf6b1d63e20f0944b2efe0f115b20e00be48fb23fceb061c54 AS node
FROM maven@sha256:99e61abcff91a9b1333463bd8451fb18495d6eba9250ac66a338b518f8278320 AS maven
FROM sonarsource/sonar-scanner-cli@sha256:6e6eca4d552695a98fb7dab84f0c1bd0885ebbfe272654d1552e24bd7f452d51 AS scanner
FROM jenkins/inbound-agent@sha256:4cdc9b77a15b2e04949bece53129e0f3cb142d4589f38ed5229abaf2d37641dc

USER root
COPY --from=python /usr/local/ /usr/local/
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm/ /usr/local/lib/node_modules/npm/
COPY --from=maven /usr/share/maven/ /usr/share/maven/
COPY --from=scanner /opt/sonar-scanner/ /opt/sonar-scanner/
ENV PATH="/opt/sonar-scanner/bin:/usr/share/maven/bin:/usr/local/bin:${PATH}"
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    CI=true
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl git libsqlite3-0 libffi8 libbz2-1.0 liblzma5 zlib1g \
    && ldconfig \
    && ln -sf /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -sf /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && npx --yes --package=playwright@1.65.1 playwright install --with-deps chromium \
    && npm install --global --no-audit --no-fund firebase-tools@15.36.0 \
    && chmod -R a+rX /opt/playwright \
    && rm -rf /var/lib/apt/lists/* /root/.npm
COPY requirements.txt requirements-ci.txt /opt/ci/
RUN python3.13 -m venv /opt/ci/venv \
    && /opt/ci/venv/bin/python -m pip install --no-cache-dir --only-binary=:all: -r /opt/ci/requirements-ci.txt \
    && /opt/ci/venv/bin/python -m pip download --only-binary=:all: --dest /opt/ci/wheels -r /opt/ci/requirements-ci.txt \
    && chmod -R a+rX /opt/ci/wheels
ENV PIP_FIND_LINKS=/opt/ci/wheels
USER jenkins
WORKDIR /home/jenkins/agent
RUN firebase setup:emulators:firestore
USER root
RUN mkdir -p /opt/firebase \
    && cp -a /home/jenkins/.cache/firebase/emulators/. /opt/firebase/ \
    && chmod -R a+rX /opt/firebase
ENV FIREBASE_EMULATORS_PATH=/opt/firebase
COPY maven-settings.xml /opt/ci/maven-settings.xml
COPY --chmod=755 entrypoint.sh /opt/ci/entrypoint.sh
COPY check_runtime.py /opt/ci/check_runtime.py
USER jenkins
