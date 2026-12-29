#!/usr/bin/env sh
# Build the pinned Go preparation tool into bin/f1dbprep.
set -eu
cd "$(dirname "$0")/../tools/f1dbprep"
mkdir -p ../../bin
CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o ../../bin/f1dbprep .
