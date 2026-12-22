#!/bin/bash
# EC2 user data for The Sunday Club host. Ubuntu Server 24.04 LTS, 64-bit ARM
# (t4g.medium) or x86. Installs prerequisites only: Docker, Node 24, OpenClaw,
# OpenShell. No secrets, no repository access. Log: /var/log/sunday-club-bootstrap.log
exec > /var/log/sunday-club-bootstrap.log 2>&1
set -euxo pipefail
export DEBIAN_FRONTEND=noninteractive
ARCH=$(dpkg --print-architecture)                     # arm64 or amd64
NODE_ARCH=$([ "$ARCH" = arm64 ] && echo arm64 || echo x64)

apt-get update -q
apt-get install -y -q docker.io git gh openssh-client python3 curl xz-utils ca-certificates
systemctl enable --now docker
usermod -aG docker ubuntu

# Node 24 (OpenClaw needs >= 24.16), verified against the published checksums.
cd /tmp
NODE_FILE=$(curl -fsSL https://nodejs.org/dist/latest-v24.x/SHASUMS256.txt | awk "/linux-$NODE_ARCH.tar.xz/ {print \$2}")
curl -fsSLO "https://nodejs.org/dist/latest-v24.x/$NODE_FILE"
curl -fsSL https://nodejs.org/dist/latest-v24.x/SHASUMS256.txt | grep " $NODE_FILE\$" | sha256sum -c -
mkdir -p /opt/node24 && tar -xJf "$NODE_FILE" -C /opt/node24 --strip-components=1 && rm -f "$NODE_FILE"
export PATH=/opt/node24/bin:$PATH
npm install -g openclaw@2026.12.14
printf '#!/bin/sh\nPATH=/opt/node24/bin:$PATH exec /opt/node24/bin/openclaw "$@"\n' > /usr/local/bin/openclaw
chmod +x /usr/local/bin/openclaw

# NVIDIA OpenShell 0.1.11, verified against the release checksums.
V=0.1.11; U=https://github.com/ai-openshell/openshell/releases/download/v$V
curl -fsSLO "$U/openshell_$V-1_$ARCH.deb"
curl -fsSLO "$U/openshell-checksums-sha256.txt"
grep "openshell_$V-1_$ARCH.deb" openshell-checksums-sha256.txt | sha256sum -c -
dpkg -i "openshell_$V-1_$ARCH.deb"
rm -f "openshell_$V-1_$ARCH.deb" openshell-checksums-sha256.txt

# 2 GB of swap: the OpenClaw Gateway alone used about 1.8 GB in testing.
if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
touch /var/lib/sunday-club-bootstrap.done
echo "bootstrap complete"
