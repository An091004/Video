# Thành phần bên thứ ba và giấy phép

DoRa gọi các thư viện/mô hình sau. Gói mã nguồn này không chứa trọng số mô hình hay binary của bên thứ ba. Bộ cài tự build tải các thư viện từ các nhà phát hành; metadata và file license đi kèm các wheel được giữ nguyên. Nếu phân phối installer cho người khác, cần rà soát giấy phép và thực hiện đầy đủ nghĩa vụ cung cấp mã nguồn tương ứng/attribution (đặc biệt với FFmpeg GPL, Piper GPL, PyInstaller và các thư viện native). Không coi tài liệu này là thay thế các nghĩa vụ đó.

- CPython — https://www.python.org/psf/license/
- PyInstaller — https://github.com/pyinstaller/pyinstaller (GPL kèm ngoại lệ bootloader)
- Inno Setup — https://jrsoftware.org/isinfo.php
- FFmpeg/Gyan essentials (libx264 GPL) — https://ffmpeg.org/legal.html ; https://www.gyan.dev/ffmpeg/builds/ ; https://github.com/GyanD/codexffmpeg
- Faster Whisper — https://github.com/SYSTRAN/faster-whisper (MIT); Whisper models — https://github.com/openai/whisper
- MarianMT Chinese–Vietnamese — https://huggingface.co/Helsinki-NLP/opus-mt-zh-vi (Apache-2.0)
- Transformers — https://github.com/huggingface/transformers (Apache-2.0)
- Piper — https://github.com/OHF-Voice/piper1-gpl (GPL-3.0)
- Piper Vietnamese voice: `vi_VN-vais1000-medium`, Rhasspy/Piper voices, trained on VAIS-1000 Vietnamese Speech Synthesis Corpus (CC BY 4.0 per model card; base voice Cori Samuel / Hi-Fi TTS reader 92). Model card: https://huggingface.co/rhasspy/piper-voices/blob/e929968/vi/vi_VN/vais1000/medium/MODEL_CARD ; corpus: https://ieee-dataport.org/documents/vais-1000-vietnamese-speech-synthesis-corpus ; https://creativecommons.org/licenses/by/4.0/ . Voice may be subject to additional rights/conditions; verify for commercial redistribution and content use.
- Demucs — https://github.com/facebookresearch/demucs (MIT; check model terms)
- PyTorch / torchaudio — https://pytorch.org/
- yt-dlp — https://github.com/yt-dlp/yt-dlp (Unlicense for source; packaged components may differ)
