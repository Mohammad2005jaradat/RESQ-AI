"""Add a README entry without overwriting any original map/setup files."""
from pathlib import Path
root=Path(__file__).resolve().parent
readme=root/'README.md';marker='<!-- RESQ_FINAL_QUICK_START -->'
section=marker+'\n## Phase Two final integration\n\nSee [Final project quick start](README_FINAL.md), [software requirements](REQUIREMENTS.md), and [data source statement](DATA_SOURCE.md). Use `run_final.bat` for native Windows Irbid, or `bash run_final.sh` for Ubuntu compact Gazebo. Docker: `docker compose -f compose.resq.yaml up --build`.\n\n'
old=readme.read_text(encoding='utf-8-sig') if readme.exists() else '# RESQ AI\n\n'
if marker not in old:
    head,sep,tail=old.partition('\n')
    readme.write_text(head+'\n\n'+section+tail.lstrip('\n') if head.startswith('#') else section+old,encoding='utf-8')
required=['setup.ps1','setup.bat','setup_resq.bat','run_resq.bat','run_boxed_irbid.bat','run_irbid_ros.bat','view_irbid.bat','pixi.toml','pixi.lock','irbid_ros.py','irbid_agent.py','irbid_worker.py','irbid_traffic.py','irbid_sensor_world.py','resq_assets.py','boxed_irbid/routes.json','environments/gz-ws/pixi.toml','environments/r2j/pixi.toml','RESQ_AI_ROS2/simulation/scenario.py','RESQ_AI_ROS2/resq/vision.py']
missing=[x for x in required if not (root/x).exists()]
if missing:
    print('Original Irbid profile incomplete (compact profile still included):');print('\n'.join('  '+x for x in missing));print('Restore the original checkout; do not synthesize missing original files.')
else:print('Required original paths present (not a live validation).')
print('README updated without removing original content. Review git diff and run privacy_check.py.')
