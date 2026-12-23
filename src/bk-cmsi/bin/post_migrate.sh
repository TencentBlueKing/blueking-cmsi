#!/bin/bash

# 如果任何命令返回一个非零退出状态（错误），脚本将会立即终止执行
set -e

# 自动化同步网关
if [ "$ENABLE_SYNC_APIGW" = "true" ]; then
  bash ./support-files/bin/sync-bk-cmsi-apigateway.sh
fi
