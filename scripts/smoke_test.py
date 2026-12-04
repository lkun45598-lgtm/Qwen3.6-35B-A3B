import argparse
import concurrent.futures
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

from settings import ROOT, API_BASE_URL, API_PORT, RELAY_PORT
MODEL = 'Qwen3.6-35B-A3B'
parser = argparse.ArgumentParser()
parser.add_argument('--base-url', default=API_BASE_URL)
parser.add_argument('--output', default=str(ROOT / 'logs/smoke_test.json'))
args = parser.parse_args()
BASE = args.base_url.rstrip('/')


def request(path, payload=None, auth=True):
    headers = {'Content-Type': 'application/json'}
    if auth:
        headers['Authorization'] = 'Bearer ' + (ROOT / 'api.key').read_text().strip()
    req = urllib.request.Request(
        BASE + path,
        data=None if payload is None else json.dumps(payload).encode(),
        headers=headers,
    )
    return urllib.request.urlopen(req, timeout=240)


def completion(messages, **kwargs):
    payload = {
        'model': MODEL, 'messages': messages, 'max_tokens': 128,
        'temperature': 0, 'chat_template_kwargs': {'enable_thinking': False},
        **kwargs,
    }
    begin = time.monotonic()
    with request('/v1/chat/completions', payload) as response:
        result = json.load(response)
    return result, round(time.monotonic() - begin, 3)


report = {'base_url': BASE, 'timestamp': time.strftime('%Y-%m-%dT%H:%M:%S%z')}
with request('/health', auth=False) as response:
    assert response.status == 200
    report['health'] = response.status
try:
    request('/v1/models', auth=False)
    raise AssertionError('Unauthenticated request was accepted')
except urllib.error.HTTPError as error:
    assert error.code == 401, error.code
    report['unauthenticated'] = error.code
with request('/v1/models') as response:
    models = json.load(response)
assert MODEL in [model['id'] for model in models['data']], models
report['models'] = models

messages = [{'role': 'user', 'content': '用中文一句话说明你可以帮助程序完成什么任务。'}]
result, seconds = completion(messages)
assert result['choices'][0]['message'].get('content'), result
report['chat'] = {'seconds': seconds, 'result': result}

stream = {
    'model': MODEL, 'messages': messages, 'max_tokens': 64,
    'temperature': 0, 'stream': True,
    'chat_template_kwargs': {'enable_thinking': False},
}
pieces = []
done = False
with request('/v1/chat/completions', stream) as response:
    for line in response:
        if not line.startswith(b'data: '):
            continue
        data = line[6:].strip()
        if data == b'[DONE]':
            done = True
            break
        chunk = json.loads(data)
        for choice in chunk.get('choices', []):
            pieces.append(choice['delta'].get('content') or '')
assert done and ''.join(pieces), {'done': done, 'pieces': pieces}
report['stream'] = {'done': done, 'content': ''.join(pieces)}

tool = {
    'type': 'function',
    'function': {
        'name': 'multiply', 'description': 'Multiply two integer numbers using this tool.',
        'parameters': {'type': 'object', 'properties': {
            'a': {'type': 'integer'}, 'b': {'type': 'integer'},
        }, 'required': ['a', 'b'], 'additionalProperties': False},
    },
}
tool_messages = [{'role': 'user', 'content': 'Call multiply with a=19 and b=23. After the tool returns, state its result.'}]
result, seconds = completion(tool_messages, tools=[tool], tool_choice='auto', max_tokens=256)
assistant = result['choices'][0]['message']
calls = assistant.get('tool_calls')
assert calls and calls[0]['function']['name'] == 'multiply', result
params = json.loads(calls[0]['function']['arguments'])
assert params == {'a': 19, 'b': 23}, params
tool_messages.append({key: assistant[key] for key in ['role', 'content', 'tool_calls'] if key in assistant})
tool_messages.append({'role': 'tool', 'tool_call_id': calls[0]['id'], 'content': str(params['a'] * params['b'])})
continued, continuation_seconds = completion(tool_messages, tools=[tool], tool_choice='auto')
assert '437' in (continued['choices'][0]['message'].get('content') or ''), continued
report['tool_round_trip'] = {
    'call_seconds': seconds, 'arguments': params, 'executed_result': 437,
    'continuation_seconds': continuation_seconds, 'continuation': continued,
}

begin = time.monotonic()
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    results = list(pool.map(lambda n: completion([{'role': 'user', 'content': f'Reply with the integer {n} only.'}]), [101, 202]))
for expected, (result, seconds) in zip([101, 202], results):
    assert str(expected) in (result['choices'][0]['message'].get('content') or ''), result
report['concurrent_two'] = {'wall_seconds': round(time.monotonic() - begin, 3), 'results': results}
Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(json.dumps({'passed': True, 'report': args.output, 'chat_seconds': report['chat']['seconds'], 'tool_result': 437, 'concurrent_wall_seconds': report['concurrent_two']['wall_seconds']}, ensure_ascii=False))
