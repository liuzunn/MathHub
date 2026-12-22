#!/bin/sh
set -eu

# Named volumes are created root-owned; the app user must own the upload directory.
mkdir -p /data/uploads
chown -R app:app /data/uploads

exec su-exec app java -XX:MaxRAMPercentage=75 -jar /app/app.jar
