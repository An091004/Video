"""Test MarianMT on a Windows runner with its own Hugging Face cache."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import traceback
from contextlib import nullcontext
from pathlib import Path
from threading import Event
from unittest.mock import patch

from pipeline import Config, Pipeline, Segment


def run_case(case: str) -> None:
    config = Config(source='', output=Path.cwd())
    if case == 'legacy-partial':
        from huggingface_hub import snapshot_download
        from transformers import MarianTokenizer

        folder = Path(snapshot_download(config.model, local_files_only=True))
        test_cache = Path(os.environ['DORA_MARIAN_SMOKE_CACHE']).resolve()
        if not test_cache.name.startswith('dora-marian-ci-') or not folder.resolve().is_relative_to(test_cache / 'hub'):
            raise AssertionError(f'Expected a temporary test cache, got {folder}')
        source_spm = folder / 'source.spm'
        source_spm.rename(folder / 'source.spm.bak')
        try:
            MarianTokenizer.from_pretrained(config.model, local_files_only=True)
        except TypeError as exc:
            if 'NoneType' not in str(exc):
                raise
            traceback.print_exc(file=sys.stdout)
            print('Reproduced the previous NoneType failure with source.spm missing.')
        else:
            raise AssertionError('The previous tokenizer load did not reproduce the failure.')
        return

    with patch('pipeline.tool', return_value='unused'):
        pipe = Pipeline(config, print, lambda step: None, Event())
    rows = [Segment(0.0, 1.0, '你好。'), Segment(1.0, 2.0, '谢谢你的帮助。')]
    offline = case in ('offline', 'missing-offline')
    connection = patch.object(socket.socket, 'connect', side_effect=AssertionError('Network used offline'))
    with (connection if offline else nullcontext()) as connect:
        if case == 'missing-offline':
            try:
                pipe.translate(rows)
            except RuntimeError as exc:
                assert 'offline' in str(exc) and 'source.spm' in str(exc), str(exc)
                print(f'Expected offline error: {exc}')
            else:
                raise AssertionError('The incomplete cache unexpectedly translated.')
        else:
            pipe.translate(rows)
            translated = [row.vi.strip() for row in rows]
            assert all(translated) and all(row.zh != row.vi for row in rows), translated
            assert 'chào' in translated[0].lower() and 'ơn' in translated[1].lower(), translated
            print(f'{case}: {translated}')
        if offline:
            connect.assert_not_called()


def main() -> None:
    with tempfile.TemporaryDirectory(prefix='dora-marian-ci-') as cache:
        env = dict(
            os.environ,
            DORA_MARIAN_SMOKE_CACHE=cache,
            HF_HOME=cache,
            HF_HUB_CACHE=str(Path(cache) / 'hub'),
        )
        env.pop('TRANSFORMERS_CACHE', None)
        for case in ('cold', 'offline', 'legacy-partial', 'missing-offline', 'repair'):
            env['HF_HUB_OFFLINE'] = '1' if case in ('offline', 'missing-offline') else '0'
            subprocess.run([sys.executable, __file__, case], env=env, check=True)


if __name__ == '__main__':
    if len(sys.argv) == 1:
        main()
    else:
        run_case(sys.argv[1])
