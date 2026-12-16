#!/bin/zsh
# 新建原生 Remotion 工程；仅写入空目录，不安装或升级依赖。
# 用法: new_project.sh <project_dir> <16x9|9x16|9x16-fusion>
set -eu
if (( $# < 1 )); then
  print -u2 'usage: new_project.sh <project_dir> [16x9|9x16|9x16-fusion]'
  exit 2
fi
python3 - "${0:A:h}/.." "$1" "${2:-16x9}" <<'PY'
import json, shutil, sys
from pathlib import Path
skill, project = (Path(x).resolve() for x in sys.argv[1:3])
layout = sys.argv[3]
if layout not in ('16x9', '9x16', '9x16-fusion'):
    sys.exit('layout must be 16x9, 9x16 or 9x16-fusion')
if project.exists() and (not project.is_dir() or any(project.iterdir())):
    sys.exit('目标目录已有内容，请使用新的空目录；现有工程保持原样。')
shutil.copytree(skill/'assets/remotion-template', project, dirs_exist_ok=True)
for folder in ('public/assets', 'out', 'audio', 'checks'):
    (project/folder).mkdir(parents=True, exist_ok=True)
shutil.copytree(skill/'components/fonts', project/'public/fonts')
shutil.copy2(skill/'components/grain.png', project/'public/grain.png')
shutil.copy2(skill/'design/tokens.json', project/'src/tokens.json')
config = json.loads((project/'project.json').read_text())
config['width'], config['height'] = (1920,1080) if layout=='16x9' else (1080,1920)
(project/'project.json').write_text(json.dumps(config,ensure_ascii=False,indent=2)+'\n')
print(f'Remotion project ready: {project} ({layout})')
print('复制源片到 public/assets/source.mp4，按探测结果修改 project.json，再 npm install；详见 references/remotion-workflow.md。')
PY
