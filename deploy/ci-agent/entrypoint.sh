#!/bin/sh
set -eu
mkdir -p "$HOME" "$HOME/.cache" "$HOME/.config"
test -r /run/jenkins-agent.secret
exec java -Xms32m -Xmx128m -jar /usr/share/jenkins/agent.jar \
  -url http://ci-gateway:8080/ -name dispensalud-ci \
  -secret @/run/jenkins-agent.secret -webSocket \
  -workDir /home/jenkins/agent/remoting
