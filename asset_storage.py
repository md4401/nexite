"""Private immutable visual files; metadata stays in the existing lead/order JSON."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
from pathlib import Path
from urllib.parse import urlparse

import brand_assets

# ponytail: ZIPs are proxied by a function; keep margin under its 4.5 MB payload ceiling.
MAX_SELECTED_BYTES = 3_500_000

def status():
    cloud = bool(os.environ.get('VERCEL') or os.environ.get('NEXITE_SERVERLESS') == '1')
    blob = bool(os.environ.get('BLOB_READ_WRITE_TOKEN'))
    return {'available': not cloud or blob, 'provider': 'blob' if blob else 'unconfigured' if cloud else 'local'}


def _path(lead_id, asset):
    key = asset.get('storage_key', '')
    if not re.fullmatch(r'[a-f0-9]{16}', lead_id) or not re.fullmatch(r'[a-f0-9]{64}\.webp', key):
        raise ValueError('Arquivo visual inválido.')
    if key != asset.get('hash', '') + '.webp':
        raise ValueError('Arquivo visual inválido.')
    return f'nexite/{lead_id}/{key}'


def _checked(content, asset):
    if not isinstance(content, bytes) or not content or len(content) > brand_assets.MAX_BYTES or hashlib.sha256(content).hexdigest() != asset['hash']:
        raise ValueError('Arquivo visual ausente ou corrompido. Reenvie a imagem antes de continuar.')
    return content


def read(root, lead_id, asset):
    key = _path(lead_id, asset)
    try:
        if status()['provider'] == 'blob':
            from vercel.blob import BlobClient
            with BlobClient() as client:
                result = client.get(key, access='private', use_cache=False, timeout=15)
                if result is None or result.status_code != 200:
                    raise ValueError('Arquivo visual indisponível.')
                content = result.content
        elif status()['provider'] == 'local':
            content = (Path(root) / key).read_bytes()
        else:
            raise ValueError('Configure armazenamento privado de imagens na hospedagem.')
        return _checked(content, asset)
    except ValueError:
        raise
    except Exception:
        raise ValueError('Não foi possível ler a imagem no armazenamento privado.') from None


def write(root, lead_id, asset, content):
    key = _path(lead_id, asset)
    _checked(content, asset)
    try:
        if status()['provider'] == 'blob':
            from vercel.blob import BlobClient
            with BlobClient() as client:
                # The content hash is the name: identical uploads have identical bytes.
                client.put(key, content, access='private', content_type='image/webp', overwrite=True)
        elif status()['provider'] == 'local':
            target = Path(root) / key
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_suffix('.' + secrets.token_hex(8) + '.tmp')
            try:
                temporary.write_bytes(content)
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)
        else:
            raise ValueError('Configure armazenamento privado de imagens na hospedagem.')
    except ValueError:
        raise
    except Exception:
        raise ValueError('Não foi possível salvar a imagem no armazenamento privado.') from None


def upload(root, lead, data):
    kit = brand_assets.normalize_visual(lead.get('visual'))
    if len(kit['assets']) >= 12:
        raise ValueError('O kit aceita até 12 imagens. Remova uma imagem sem uso antes de enviar outra.')
    try:
        encoded = data.get('file', '')
        if not isinstance(encoded, str) or len(encoded) > 4_194_304:
            raise ValueError()
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError):
        raise ValueError('Envie uma imagem JPEG, PNG ou WebP estática de até 3 MB.') from None
    content, metadata = brand_assets.process_image(raw)
    source = str(data.get('source_url') or '').strip()
    if source and (len(source) > 2000 or urlparse(source).scheme not in ('https', 'http') or not urlparse(source).hostname or urlparse(source).username or urlparse(source).password):
        raise ValueError('Origem da imagem inválida.')
    asset = {key: metadata[key] for key in ('width', 'height', 'mime', 'hash', 'storage_key')}
    asset.update(id=secrets.token_hex(12), kind=data.get('kind'), source_url=source)
    for key, limit in (('alt', 240), ('identity_evidence', 2000), ('permission_evidence', 2000)):
        if not isinstance(data.get(key, ''), str):
            raise ValueError('Descrição ou evidência inválida.')
        asset[key] = data.get(key, '').strip()[:limit]
    for key in ('identity_confirmed', 'permission_confirmed'):
        asset[key] = data.get(key, False)
    if not asset['alt']:
        raise ValueError('Descreva a imagem para quem usa leitor de tela.')
    if any(old['hash'] == asset['hash'] and old['kind'] == asset['kind'] for old in kit['assets']):
        raise ValueError('Esta imagem já está no kit visual.')
    kit['assets'].append(asset)
    if asset['kind'] == 'logo' or 'palette_suggestion' not in kit:
        kit['palette_suggestion'] = metadata['palette_suggestion']
    kit = brand_assets.normalize_visual(kit)
    write(root, lead['id'], asset, content)
    lead['visual'] = kit


def active(lead):
    selected = brand_assets.selected_assets(lead.get('visual'))
    values = [selected['logo'], selected['cover'], *selected['gallery']]
    return list({asset['id']: asset for asset in values if asset}.values())


def signature(kit):
    normalized = brand_assets.normalize_visual(kit)
    palette = normalized.get('palette') or {}
    return normalized['selection'], palette if palette.get('confirmed') else None


def urls(assets, prefix=None):
    return {asset['id']: (prefix + '/' + asset['id'] if prefix else 'assets/' + asset['storage_key']) for asset in assets}


def files(root, lead_id, assets):
    content = {}
    for asset in assets:
        key = asset['storage_key']
        if key not in content:
            content[key] = read(root, lead_id, asset)
            if sum(map(len, content.values())) > MAX_SELECTED_BYTES:
                raise ValueError('As imagens selecionadas ultrapassam 3,5 MB após otimização. Selecione menos fotos para garantir o download do site.')
    return content


def add_zip(archive, root, lead_id, assets):
    for key, content in files(root, lead_id, assets).items():
        archive.writestr('assets/' + key, content)
    manifest = []
    for asset in assets:
        manifest.append({key: asset[key] for key in ('id', 'hash', 'mime', 'width', 'height', 'alt')})
    if manifest:
        archive.writestr('assets/manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2))
