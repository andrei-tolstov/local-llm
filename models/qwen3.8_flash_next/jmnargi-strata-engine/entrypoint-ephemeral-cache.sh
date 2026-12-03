#!/bin/sh
set -u

CACHE_DIR="${CONV_CACHE_DIR:-}"

wipe_cache() {
  if [ -n "$CACHE_DIR" ] && [ "$CACHE_DIR" != "/" ]; then
    rm -rf "$CACHE_DIR"/* "$CACHE_DIR"/.[!.]* "$CACHE_DIR"/..?* 2>/dev/null || true
    mkdir -p "$CACHE_DIR"
  fi
}

wipe_cache

./docker-entrypoint.sh "$@" &
CHILD=$!

cleanup() {
  kill -TERM "$CHILD" 2>/dev/null || true
  wait "$CHILD" 2>/dev/null || true
  wipe_cache
  exit 0
}

trap cleanup TERM INT

wait "$CHILD"
RC=$?
wipe_cache
exit "$RC"
