"""Exercise current benchmark Gateway + OpenHands round driver twice."""
import json
import os
import sys
import time
import uuid
from pathlib import Path

from settings import ROOT, API_BASE_URL, API_PORT, RELAY_PORT
if not os.environ.get('BENCHMARK_REPO'):
    raise SystemExit('Set BENCHMARK_REPO in config.env or the environment first.')
REPO = Path(os.environ['BENCHMARK_REPO']).expanduser().resolve()
os.chdir(REPO)
sys.path.insert(0, str(REPO))
out = REPO / 'outputs/audits' / ('qwen36_api_' + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()))
out.mkdir(parents=True)
(out / 'tmp').mkdir()
os.environ['TMPDIR'] = str(out / 'tmp')
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
import tempfile
tempfile.tempdir = str(out / 'tmp')
import docker
from config import Config
from harness.runtime.builder_config import BuilderConfig
from harness.runtime.docker.builder_images import DockerBuilderImageBuilder
from harness.runtime.docker.config import ResourceLimits
from harness.runtime.docker.provider_gateway import DockerProviderGateway
from harness.runtime.docker.runner import DockerContainerRunner
from harness.runtime.docker.session import _builder_container_environment, _builder_container_command

Config.BUILDER_PROVIDER = 'openai'
Config.BUILDER_BASE_URL = 'http://' + (ROOT / 'docker-bridge.ip').read_text().strip() + f':{RELAY_PORT}/v1'
Config.BUILDER_API_KEY = (ROOT / 'api.key').read_text().strip()
Config.BUILDER_MODEL = 'Qwen3.6-35B-A3B'
Config.BUILDER_MODEL_REASONING_EFFORT = None
Config.OPENAI_API_MODE = 'chat_completions'

home = out / 'home'
work = out / 'repo'
home.mkdir()
work.mkdir()
client = docker.from_env(timeout=600)
case_image = client.images.get(os.environ['BENCHMARK_CASE_IMAGE'])
resolved = DockerBuilderImageBuilder(
    dockerfile=REPO / 'docker/Dockerfile.builder-python',
    manifest_path=REPO / 'docker/builders.yaml', output_dir=out, client=client,
).prepare(case_image.id, 'openhands')
print('BUILDER_IMAGE', json.dumps(resolved.to_metadata()), flush=True)
gateway = DockerProviderGateway(
    client=client, runner=DockerContainerRunner(client), image=case_image.id,
    config=BuilderConfig.from_mapping({'backend': 'openhands', 'limits': {
        'round_timeout_s': 600, 'max_requests': 20, 'max_concurrency': 1, 'max_bytes': 8000000,
    }}),
    entrypoint=REPO / 'harness/runtime/entrypoints/provider_gateway.py',
    output_dir=out / 'gateway', resources=ResourceLimits(memory='2g', shm_size='256m', pids_limit=256),
)
container = None
try:
    endpoint = gateway.start()
    env = {
        'HOME': '/benchmark/builder-home', 'PYTHONDONTWRITEBYTECODE': '1',
        **(_builder_container_environment('openhands', endpoint) or {}),
        'BENCHMARK_GATEWAY_TOKEN': endpoint.token,
        'OPENHANDS_MODEL': 'openai/Qwen3.6-35B-A3B',
        'OPENHANDS_LLM_BASE_URL': endpoint.url,
        'OPENHANDS_WORKSPACE': '/benchmark/run/repo',
        'OPENHANDS_RESUME_REQUIRED': '0',
    }
    prompts = [
        'This is an isolated API transport smoke test. Use a terminal command to write exactly QWEN36_NATIVE_OK into /benchmark/run/repo/transport.txt, then finish immediately. Do not inspect other files or install packages.',
        'Continue the same conversation. Use a terminal command to read /benchmark/run/repo/transport.txt, then create /benchmark/run/repo/resumed.txt containing its content followed by _RESUMED. Finish immediately. Do not install anything.',
    ]
    for i, prompt in enumerate(prompts):
        (out / f'prompt{i}.txt').write_text(prompt)
    volumes = {
        str(home): {'bind': '/benchmark/builder-home', 'mode': 'rw'},
        str(work): {'bind': '/benchmark/run/repo', 'mode': 'rw'},
        str(out / 'prompt0.txt'): {'bind': '/probe/prompt0.txt', 'mode': 'ro'},
        str(out / 'prompt1.txt'): {'bind': '/probe/prompt1.txt', 'mode': 'ro'},
        str(REPO / 'harness/runtime/entrypoints/openhands_round.py'): {'bind': '/probe/round.py', 'mode': 'ro'},
    }
    container = client.containers.create(
        resolved.image_id, _builder_container_command('openhands'), entrypoint=[],
        network=endpoint.network_name, user=f'{os.getuid()}:{os.getgid()}',
        working_dir='/benchmark/run/repo', environment=env, volumes=volumes,
        mem_limit='6g', pids_limit=512,
    )
    container.start()
    print('NATIVE_STARTED', container.id[:12], str(out), flush=True)
    session = str(uuid.uuid4())
    exits = []
    for i in range(2):
        command = f'timeout 600 /opt/builder-agent/venv/bin/python /probe/round.py {session} < /probe/prompt{i}.txt'
        if i:
            command = 'OPENHANDS_RESUME_REQUIRED=1 ' + command
        code, logs = container.exec_run(['sh', '-c', command], demux=False)
        text = logs.decode(errors='replace').replace(endpoint.token, '[REDACTED]').replace(Config.BUILDER_API_KEY, '[REDACTED]')
        (out / f'round{i}.jsonl').write_text(text)
        exits.append(code)
        print('NATIVE_ROUND', i, 'exit', code, flush=True)
        if code:
            print(text[-2000:], flush=True)
            break
    container.reload()
    (out / 'server.log').write_text(container.logs().decode(errors='replace').replace(endpoint.token, '[REDACTED]').replace(Config.BUILDER_API_KEY, '[REDACTED]'))
    initial_ok = (work / 'transport.txt').exists() and (work / 'transport.txt').read_text().strip() == 'QWEN36_NATIVE_OK'
    resume_ok = (work / 'resumed.txt').exists() and (work / 'resumed.txt').read_text().strip() == 'QWEN36_NATIVE_OK_RESUMED'
    report = {
        'driver_exits': exits, 'tool_file_verified': initial_ok, 'resume_verified': resume_ok,
        'oom_killed': container.attrs['State']['OOMKilled'], 'image': resolved.to_metadata(),
        'output_dir': str(out), 'passed': exits == [0, 0] and initial_ok and resume_ok,
    }
    (out / 'report.json').write_text(json.dumps(report, indent=2))
    (ROOT / 'logs/native_agent_test.json').write_text(json.dumps(report, indent=2))
    print('NATIVE_RESULT', json.dumps(report), flush=True)
    assert report['passed'], report
finally:
    if container is not None:
        container.remove(force=True)
    gateway.close()
    client.close()
