FROM jenkins/jenkins@sha256:74401de6a6f92e1afe1b02d1c8e3d0c33f263bfb5275dd8813f9150355f2367b
# This local controller validates the declarative DSL. Production uses a separate agent.
COPY jenkins-plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN jenkins-plugin-cli --latest false --plugin-file /usr/share/jenkins/ref/plugins.txt
COPY init-local.groovy /usr/share/jenkins/ref/init.groovy.d/init-local.groovy
