#!/bin/bash

echo "===================================="
echo " PROFORGE AI GAME STUDIO - AAA"
echo "===================================="

echo ""
echo "===== CPU ====="
nproc
uptime

echo ""
echo "===== RAM ====="
free -h

echo ""
echo "===== DISK ====="
df -h /

echo ""
echo "===== REPOSITORIES ====="
find /opt/proforge/repositories \
-mindepth 2 -maxdepth 2 \
-type d -name .git | wc -l

echo ""
echo "===== REPOSITORY SIZES ====="
du -sh /opt/proforge/repositories/* 2>/dev/null | sort -hr

echo ""
echo "===== RESOURCE PROTECTION ====="
systemctl show proforge.slice \
-p ActiveState \
-p MemoryCurrent \
-p MemoryHigh \
-p MemoryMax \
-p CPUQuotaPerSecUSec \
-p TasksCurrent \
-p TasksMax

echo ""
echo "===== SOFTWARE ====="
node -v
npm -v
python3 --version
git --version
cmake --version | head -1
ffmpeg -version | head -1

echo ""
echo "===================================="
