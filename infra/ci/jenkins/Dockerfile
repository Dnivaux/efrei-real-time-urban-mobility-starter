# Image Jenkins « tout-en-un » pour le pipeline : Docker CLI, kubectl, Python 3.12 (uv),
# Node 22, sonar-scanner. Configuration as Code (JCasC) : aucun clic nécessaire.
FROM jenkins/jenkins:2.580.3-lts-jdk21

USER root
ARG KUBECTL_VERSION=v1.31.4
ARG SONAR_SCANNER_VERSION=6.2.1.4610
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl gnupg unzip git \
    && install -m 0755 -d /etc/apt/keyrings \
    && curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc \
    && echo "deb [signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $(. /etc/os-release && echo $VERSION_CODENAME) stable" > /etc/apt/sources.list.d/docker.list \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends docker-ce-cli docker-buildx-plugin nodejs \
    && curl -fsSLo /usr/local/bin/kubectl "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/$(dpkg --print-architecture)/kubectl" \
    && chmod +x /usr/local/bin/kubectl \
    && curl -fsSLo /tmp/scanner.zip "https://binaries.sonarsource.com/Distribution/sonar-scanner-cli/sonar-scanner-cli-${SONAR_SCANNER_VERSION}.zip" \
    && unzip -q /tmp/scanner.zip -d /opt && ln -s /opt/sonar-scanner-${SONAR_SCANNER_VERSION}/bin/sonar-scanner /usr/local/bin/sonar-scanner \
    && rm -rf /tmp/scanner.zip /var/lib/apt/lists/*

# Python 3.12 (version du projet, indépendante de celle de la distribution) installé par uv.
# /usr/local/bin/python3.12 est un petit script et non un lien symbolique : un venv créé
# depuis un lien pointerait vers /usr/local/bin et ce Python « standalone » ne retrouverait
# plus sa bibliothèque standard (erreur « No module named 'encodings' » dans ensurepip).
COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /usr/local/bin/uv
RUN UV_PYTHON_INSTALL_DIR=/opt/python uv python install 3.12 \
    && ln -s "$(dirname "$(dirname "$(UV_PYTHON_INSTALL_DIR=/opt/python uv python find 3.12)")")" /opt/python/3.12 \
    && printf '#!/bin/sh\nexec /opt/python/3.12/bin/python3.12 "$@"\n' > /usr/local/bin/python3.12 \
    && chmod 0755 /usr/local/bin/python3.12 \
    && python3.12 -m venv /tmp/venv-check && /tmp/venv-check/bin/pip --version \
    && rm -rf /tmp/venv-check

USER jenkins
ENV JAVA_OPTS="-Djenkins.install.runSetupWizard=false" \
    CASC_JENKINS_CONFIG=/var/jenkins_home/casc.yaml
COPY --chown=jenkins:jenkins plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt
COPY --chown=jenkins:jenkins casc.yaml /var/jenkins_home/casc.yaml
