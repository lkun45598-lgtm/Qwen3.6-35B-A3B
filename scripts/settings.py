"""Paths and endpoint settings for the public deployment scripts."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / 'config.env', override=True)
API_PORT = int(os.environ.get('API_PORT', '8001'))
RELAY_PORT = int(os.environ.get('RELAY_PORT', '18001'))
API_BASE_URL = f'http://127.0.0.1:{API_PORT}'
