import json
import time
import urllib.request
from pathlib import Path

from transformers import AutoTokenizer

from settings import ROOT, API_BASE_URL, API_PORT, RELAY_PORT
tokenizer = AutoTokenizer.from_pretrained(ROOT / 'model', local_files_only=True)
code = 'Q36LONG497'
prefix = f'The verification code is {code}. Remember it. The following is irrelevant filler.\n'
suffix = '\nWhat is the verification code at the beginning? Reply with that code only.'
unit = ' alpha beta gamma delta'
unit_tokens = len(tokenizer.encode(unit, add_special_tokens=False))
content = prefix + unit * (200000 // unit_tokens) + suffix
messages = [{'role': 'user', 'content': content}]
input_tokens = len(tokenizer.apply_chat_template(messages, add_generation_prompt=True, enable_thinking=False))
assert 190000 < input_tokens < 262000, input_tokens
payload = {'model': 'Qwen3.6-35B-A3B', 'messages': messages, 'temperature': 0, 'max_tokens': 32, 'chat_template_kwargs': {'enable_thinking': False}}
key = (ROOT / 'api.key').read_text().strip()
request = urllib.request.Request(API_BASE_URL + '/v1/chat/completions', data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key})
print(json.dumps({'starting_long_context_test': input_tokens}), flush=True)
started = time.monotonic()
with urllib.request.urlopen(request, timeout=900) as response:
    result = json.load(response)
answer = result['choices'][0]['message'].get('content') or ''
transport_passed = result.get('usage', {}).get('prompt_tokens', 0) > 190000 and bool(answer)
report = {'input_tokens_local': input_tokens, 'seconds': round(time.monotonic() - started, 3), 'expected_code': code, 'result': result, 'transport_passed': transport_passed, 'retrieval_verified': code in answer}
(ROOT / 'logs/long_context_test.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(json.dumps({'transport_passed': transport_passed, 'retrieval_verified': report['retrieval_verified'], 'usage': result.get('usage'), 'seconds': report['seconds'], 'answer': answer}), flush=True)
assert transport_passed, report
