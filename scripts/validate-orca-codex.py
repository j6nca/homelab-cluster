#!/usr/bin/env python3
"""Check the rendered Orca deployment and its Codex configuration."""
import pathlib
import sys
import tomllib

import yaml

rendered = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else 'rendered')

def docs(path):
    return [doc for doc in yaml.safe_load_all(path.read_text()) if isinstance(doc, dict)]

resources = docs(rendered / 'ks__apps__base__ai__orca__release.yaml')
config = next(d for d in resources if d.get('kind') == 'ConfigMap' and d['metadata']['name'] == 'orca-codex')
native = tomllib.loads(config['data']['chatgpt.toml'])
legacy = tomllib.loads(config['data']['config.toml'])
assert native['model'] == 'gpt-6.3-astra'
assert native['forced_login_method'] == 'chatgpt'
assert native['cli_auth_credentials_store'] == 'file'
assert legacy['model_provider'] == 'litellm'
assert legacy['model_providers']['litellm']['env_key'] == 'LITELLM_API_KEY'
assert 'auth.json' not in config['data']

deployment = next(d for d in docs(rendered / 'helm__orca__orca.yaml') if d.get('kind') == 'Deployment')
spec = deployment['spec']['template']['spec']
container = next(c for c in spec['containers'] if c['name'] == 'orca')
env = {e['name']: e for e in container['env']}
assert env['CODEX_HOME']['value'] == '/home/node/.codex-chatgpt'
assert 'secretKeyRef' in env['LITELLM_API_KEY']['valueFrom']
assert any(m['name'] == 'home' and m['mountPath'] == '/home/node' for m in container['volumeMounts'])
assert any(v['name'] == 'home' and v['persistentVolumeClaim']['claimName'] == 'orca-home' for v in spec['volumes'])
init = next(c for c in spec['initContainers'] if c['name'] == 'codex-config')
assert any(m['name'] == 'home' and m['mountPath'] == '/home/node' for m in init['volumeMounts'])
assert any(m['name'] == 'codex-config' and m['mountPath'] == '/codex-seed' and m['readOnly'] for m in init['volumeMounts'])
assert any(v['name'] == 'codex-config' and v['configMap']['name'] == 'orca-codex' for v in spec['volumes'])
assert 'chmod 700 /home/node/.codex-chatgpt' in init['args'][0]
assert '[ ! -L /home/node/.codex-chatgpt/config.toml ]' in init['args'][0]
assert 'cp /codex-seed/config.toml /home/node/.codex/config.toml' in init['args'][0]
assert 'cp /codex-seed/chatgpt.toml /home/node/.codex-chatgpt/config.toml' in init['args'][0]
print('Orca Codex rendered configuration OK')
