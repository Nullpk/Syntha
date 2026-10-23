"""Download a pinned training checkpoint with resumable checked ranges."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import time
import requests
from huggingface_hub import HfApi, hf_hub_download

ROOT = Path(__file__).resolve().parents[1]/'services/ai-core'
REPO = 'unsloth/Qwen2.5-3B-Instruct-bnb-4bit'
REVISION = '2672b588848527e456d320c11926c794539f47d5'


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(8*1024*1024), b''):
            value.update(block)
    return value.hexdigest()


def main():
    target = ROOT/'models'/'training-base'/REVISION
    target.mkdir(parents=True, exist_ok=True)
    info = HfApi().model_info(REPO, revision=REVISION, files_metadata=True)
    weights = [f for f in info.siblings if f.rfilename.endswith('.safetensors')]
    for file in info.siblings:
        if file.rfilename.endswith(('.json','.txt','.model')) or file.rfilename == 'LICENSE':
            hf_hub_download(REPO,file.rfilename,revision=REVISION,local_dir=target)
    block_size = 32*1024*1024
    for file in weights:
        destination = target/file.rfilename
        expected_hash = file.lfs.sha256
        if destination.is_file() and digest(destination) == expected_hash:
            continue
        pieces = target/(file.rfilename+'.parts')
        pieces.mkdir(exist_ok=True)
        url = f'https://huggingface.co/{REPO}/resolve/{REVISION}/{file.rfilename}'
        chunks = list(range(0,file.size,block_size))
        def fetch(start):
            end = min(start+block_size,file.size)-1
            piece = pieces/str(start)
            if piece.is_file() and piece.stat().st_size == end-start+1:
                return
            for attempt in range(5):
                try:
                    with requests.get(url,headers={'Range':f'bytes={start}-{end}'},stream=True,timeout=(15,45)) as response:
                        response.raise_for_status()
                        if response.status_code != 206 or response.headers.get('Content-Range') != f'bytes {start}-{end}/{file.size}':
                            raise ValueError('Server did not return the requested byte range.')
                        temporary = piece.with_suffix('.partial')
                        with temporary.open('wb') as output:
                            for data in response.iter_content(1024*1024):
                                output.write(data)
                    if temporary.stat().st_size != end-start+1:
                        raise ValueError('Incomplete range.')
                    temporary.replace(piece)
                    return
                except Exception:
                    if attempt == 4:
                        raise
                    time.sleep(attempt+1)
        with ThreadPoolExecutor(max_workers=32) as pool:
            futures = [pool.submit(fetch,start) for start in chunks]
            done = 0
            for future in as_completed(futures):
                future.result()
                done += 1
                if done % 4 == 0 or done == len(chunks):
                    print(f'{file.rfilename}: {done}/{len(chunks)} chunks',flush=True)
        with destination.open('wb') as output:
            for start in chunks:
                with (pieces/str(start)).open('rb') as source:
                    for block in iter(lambda: source.read(8*1024*1024),b''):
                        output.write(block)
        if digest(destination) != expected_hash:
            raise ValueError('Checkpoint checksum mismatch; refusing to train.')
        # Delete only the exact part files created by this downloader.
        for start in chunks:
            (pieces/str(start)).unlink()
        pieces.rmdir()
        print(f'Verified {file.rfilename}',flush=True)
    manifest = {'repo':REPO,'revision':REVISION,'local_path':str(target),
                'weights':{file.rfilename:file.lfs.sha256 for file in weights}}
    (ROOT/'logs'/'nullpk-training-base.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(json.dumps(manifest),flush=True)


if __name__ == '__main__':
    main()
