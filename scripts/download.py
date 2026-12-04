import hashlib
import json
import os
import struct
from pathlib import Path

from settings import ROOT, API_BASE_URL, API_PORT, RELAY_PORT
os.environ['MODELSCOPE_CACHE'] = str(ROOT / 'cache/modelscope')
os.environ['MODELSCOPE_DOWNLOAD_PARALLEL_WORKERS'] = '4'
os.environ['HF_HOME'] = str(ROOT / 'cache/huggingface')
os.environ['TMPDIR'] = str(ROOT / 'tmp')
from modelscope import snapshot_download

model = Path(snapshot_download(
    'Qwen/Qwen3.6-35B-A3B', local_dir=str(ROOT / 'model'), max_workers=4,
    ignore_patterns=['*.md', '*.png', '*.jpg', '*.jpeg', '*.mp4'],
))
index_file = model / 'model.safetensors.index.json'
index = json.loads(index_file.read_text())
shards = sorted(set(index['weight_map'].values()))
report = {'source': 'ModelScope official Qwen/Qwen3.6-35B-A3B', 'model_dir': str(model), 'index_sha256': hashlib.sha256(index_file.read_bytes()).hexdigest(), 'index_tensor_bytes': index['metadata']['total_size'], 'shards': []}
for name in shards:
    file = model / name
    with file.open('rb') as stream:
        header_length = struct.unpack('<Q', stream.read(8))[0]
        if not 0 < header_length < 100_000_000:
            raise ValueError(f'Invalid safetensors header in {name}: {header_length}')
        header = json.loads(stream.read(header_length))
    tensors = {key: value for key, value in header.items() if key != '__metadata__'}
    expected_names = {key for key, value in index['weight_map'].items() if value == name}
    assert expected_names <= tensors.keys(), (name, expected_names - tensors.keys())
    end = max(value['data_offsets'][1] for value in tensors.values())
    assert file.stat().st_size == 8 + header_length + end, name
    report['shards'].append({'name': name, 'bytes': file.stat().st_size, 'tensors': len(tensors)})
for name in ['config.json', 'tokenizer_config.json', 'tokenizer.json', 'chat_template.jinja']:
    assert (model / name).is_file(), f'Missing model artifact: {name}'
report['weight_file_bytes'] = sum(shard['bytes'] for shard in report['shards'])
(ROOT / 'logs/download_report.json').write_text(json.dumps(report, indent=2))
print(json.dumps({'verified_shards': len(shards), 'weight_file_bytes': report['weight_file_bytes'], 'report': str(ROOT / 'logs/download_report.json')}, indent=2), flush=True)
