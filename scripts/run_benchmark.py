"""Use Qwen3.6 for the Builder in this process; preserve the shared .env."""
import os
import sys
from pathlib import Path

from settings import ROOT, API_BASE_URL, API_PORT, RELAY_PORT
if not os.environ.get('BENCHMARK_REPO'):
    raise SystemExit('Set BENCHMARK_REPO in config.env or the environment first.')
REPO = Path(os.environ['BENCHMARK_REPO']).expanduser().resolve()
os.chdir(REPO)
sys.path.insert(0, str(REPO))
from config import Config

Config.BUILDER_PROVIDER = 'openai'
Config.BUILDER_BASE_URL = 'http://' + (ROOT / 'docker-bridge.ip').read_text().strip() + f':{RELAY_PORT}/v1'
Config.BUILDER_API_KEY = (ROOT / 'api.key').read_text().strip()
Config.BUILDER_MODEL = 'Qwen3.6-35B-A3B'
Config.BUILDER_MODEL_REASONING_EFFORT = None
Config.OPENAI_API_MODE = 'chat_completions'

from run import main

if __name__ == '__main__':
    raise SystemExit(main())
