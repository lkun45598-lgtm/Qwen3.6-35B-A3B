"""Wait briefly for the Docker relay, then verify its authenticated model list."""
import json
import time
import urllib.error
import urllib.request

from settings import ROOT, RELAY_PORT

bridge = (ROOT / 'docker-bridge.ip').read_text().strip()
key = (ROOT / 'api.key').read_text().strip()
request = urllib.request.Request(
    f'http://{bridge}:{RELAY_PORT}/v1/models',
    headers={'Authorization': 'Bearer ' + key},
)
for attempt in range(20):
    try:
        with urllib.request.urlopen(request, timeout=2) as response:
            models = json.load(response)['data']
        if 'Qwen3.6-35B-A3B' not in [model['id'] for model in models]:
            raise SystemExit('Docker relay returned a different model.')
        print(f'Authenticated Docker relay verified at {bridge}:{RELAY_PORT}.')
        break
    except urllib.error.HTTPError as error:
        raise SystemExit(f'Docker relay rejected verification: HTTP {error.code}.')
    except urllib.error.URLError:
        if attempt == 19:
            raise SystemExit('Docker relay did not become reachable; inspect logs/relay.log.')
        time.sleep(0.2)
