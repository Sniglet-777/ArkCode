#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="${HARNESS_SANDBOX_IMAGE:-code-agent-harness-test:local}"
DOCKER_COMMAND="${HARNESS_DOCKER_COMMAND:-sudo docker}"

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required" >&2
  exit 1
fi

if ! command -v "${DOCKER_COMMAND%% *}" >/dev/null 2>&1; then
  echo "Docker command is not available: ${DOCKER_COMMAND}" >&2
  exit 1
fi

if ! ${DOCKER_COMMAND} image inspect "${IMAGE}" >/dev/null 2>&1; then
  if ! command -v busybox >/dev/null 2>&1; then
    echo "busybox-static is required to build the local test image." >&2
    echo "Install in WSL with: sudo apt-get install -y busybox-static" >&2
    exit 1
  fi

  build_dir="$(mktemp -d)"
  trap 'rm -rf "${build_dir}"' EXIT
  cp "$(command -v busybox)" "${build_dir}/busybox"
  cp "${ROOT}/tests/fixtures/busybox.Dockerfile" "${build_dir}/Dockerfile"
  ${DOCKER_COMMAND} build -t "${IMAGE}" "${build_dir}"
fi

export HARNESS_DOCKER_COMMAND="${DOCKER_COMMAND}"
export HARNESS_SANDBOX_IMAGE="${IMAGE}"

cd "${ROOT}"
python3 -m pytest tests/test_docker_integration.py -q -s
