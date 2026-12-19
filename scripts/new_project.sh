#!/bin/zsh
# 兼容原有两参数入口。没有锁声的工程只是脚手架，不能冒充定剪。
set -eu
if (( $# < 1 || $# > 3 )); then
  print -u2 'usage: new_project.sh <project_dir> [16x9|9x16|9x16-fusion] [script|live|mixed]'
  exit 2
fi
exec python3 -B "${0:A:h}/studio.py" "$1" "${2:-16x9}" "${3:-live}"
