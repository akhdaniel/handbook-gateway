#!/bin/sh
# Starts the image like Cloud Run does, and asks it two questions.
set -eu
IMAGE=$1
docker image ls "$IMAGE"
docker run -d --name gw -p 8080:9000 -e PORT=9000 -e TENANTS=smoke-key:smoke:6000:2 "$IMAGE" > /dev/null
trap 'docker logs gw; docker rm -f gw > /dev/null' EXIT

for i in $(seq 1 30); do
  curl -fs localhost:8080/health && break
  sleep 0.5
done
echo
echo "user inside the container: $(docker exec gw id -u)"
echo "without a valid key: $(curl -s -o /dev/null -w '%{http_code}' -H 'x-api-key: wrong' -H 'content-type: application/json' -d '{"prompt":"hi"}' localhost:8080/v1/ask)"
curl -fsN -H 'x-api-key: smoke-key' -H 'content-type: application/json' -d '{"prompt":"hi","max_tokens":3}' localhost:8080/v1/ask | tee answer.txt
grep -q '\[DONE\]' answer.txt
