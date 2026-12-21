#!/bin/sh
set -e
apt-get update -qq && apt-get install -y -qq iproute2 iputils-ping >/dev/null
echo client-ready
exec sleep infinity
