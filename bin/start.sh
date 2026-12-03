#!/bin/bash

# 如果任何命令返回一个非零退出状态（错误），脚本将会立即终止执行
set -e

if [[ -n "${PROMETHEUS_MULTIPROC_DIR:-}" ]]; then
    mkdir -p "${PROMETHEUS_MULTIPROC_DIR}"
    rm -f -- "${PROMETHEUS_MULTIPROC_DIR}"/*.db
fi

exec gunicorn bkcmsi.wsgi \
    --config bkcmsi/config/gunicorn.py \
    -k gevent \
    -w 4 \
    -b "${GUNICORN_BIND:-[::]:5000}" \
    --max-requests 10240 \
    --timeout 65 \
    --access-logfile - \
    --error-logfile - \
    --access-logformat '[%(h)s] %({request_id}i)s %(u)s %(t)s "%(r)s" %(s)s %(D)s %(b)s "%(f)s" "%(a)s"'
