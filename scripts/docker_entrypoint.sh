#!/bin/sh
# Decode base64 credential env vars into /tmp before starting the app.
set -e

if [ -n "$APNS_KEY_B64" ]; then
  printf '%s' "$APNS_KEY_B64" | base64 -d > /tmp/apns_key.p8
  chmod 600 /tmp/apns_key.p8
  export APNS_KEY_PATH=/tmp/apns_key.p8
fi

if [ -n "$FIREBASE_CREDENTIALS_B64" ]; then
  printf '%s' "$FIREBASE_CREDENTIALS_B64" | base64 -d > /tmp/firebase-adminsdk.json
  chmod 600 /tmp/firebase-adminsdk.json
  export FIREBASE_CREDENTIALS=/tmp/firebase-adminsdk.json
fi

if [ -n "$BIGQUERY_CREDENTIALS_B64" ]; then
  printf '%s' "$BIGQUERY_CREDENTIALS_B64" | base64 -d > /tmp/bigquery-key.json
  chmod 600 /tmp/bigquery-key.json
  export GOOGLE_APPLICATION_CREDENTIALS=/tmp/bigquery-key.json
  export BIGQUERY_CREDENTIALS=/tmp/bigquery-key.json
fi

exec "$@"
