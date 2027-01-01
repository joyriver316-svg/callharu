import sys

if sys.platform == "win32":
    raise RuntimeError("Model installation and inference are server-only. Use cmd/Callharu-Start.cmd.")

from pathlib import Path
import argparse
import sentencepiece

from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parents[1] / ".models"
ASR_PATH = ROOT / "zipformer-ko"
TTS_PATH = ROOT / "supertonic-3"
WHISPER_PATH = ROOT / "whisper-small"


def install_asr():
    print("Checking the Korean Zipformer model files (about 140 MB)...", flush=True)
    snapshot_download(
        repo_id="k2-fsa/sherpa-onnx-streaming-zipformer-korean-2024-06-16",
        revision="84fd200583460a3adb7f68b8dd6a740359a775ff",
        local_dir=ASR_PATH,
        allow_patterns=[
            "encoder-epoch-99-avg-1.int8.onnx", "decoder-epoch-99-avg-1.onnx",
            "joiner-epoch-99-avg-1.int8.onnx", "tokens.txt", "bpe.model",
        ],
        max_workers=3,
    )
    export_zipformer_vocab()


def export_zipformer_vocab():
    tokenizer = sentencepiece.SentencePieceProcessor(model_file=str(ASR_PATH / 'bpe.model'))
    vocab = ASR_PATH / 'bpe.vocab'
    temporary = vocab.with_suffix('.vocab.tmp')
    with temporary.open('w', encoding='utf-8') as output:
        for piece in range(tokenizer.get_piece_size()):
            print(tokenizer.id_to_piece(piece), tokenizer.get_score(piece), sep='\t', file=output)
    temporary.replace(vocab)


def install_whisper():
    print("Checking the local Whisper model files (about 470 MB)...", flush=True)
    snapshot_download(
        repo_id="Systran/faster-whisper-small",
        revision="536b0662742c02347bc0e980a01041f333bce120",
        local_dir=WHISPER_PATH,
        allow_patterns=["config.json", "model.bin", "tokenizer.json", "vocabulary.*", "preprocessor_config.json"],
        max_workers=3,
    )


def install_tts():
    print("Checking the Supertonic model files (about 400 MB)...", flush=True)
    snapshot_download(
        repo_id="supertone-oss-archive/supertonic-3",
        revision="aafc6e32416a594460b32413efc49d7fe4ce6d46",
        local_dir=TTS_PATH,
        allow_patterns=["onnx/*", "voice_styles/F1.json", "voice_styles/F2.json", "voice_styles/M1.json", "config.json", "LICENSE"],
        max_workers=3,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    models = parser.add_mutually_exclusive_group()
    models.add_argument("--asr-only", action="store_true")
    models.add_argument("--tts-only", action="store_true")
    options = parser.parse_args()
    if not options.tts_only:
        install_asr()
        install_whisper()
    if not options.asr_only:
        install_tts()
