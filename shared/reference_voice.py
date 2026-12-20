"""Local OpenVoice V2 tone conversion for the supplied reference recording."""
from pathlib import Path

import av
import numpy as np
import onnxruntime as ort

from shared.setup_models import ROOT

REFERENCE = Path(__file__).resolve().parents[1] / "reference_voice.mp3"
MODELS = ROOT / "openvoice-v2" / "int8"
RATE = 22050
FFT_SIZE = 1024
HOP = 256
WINDOW = np.hanning(FFT_SIZE + 1)[:-1].astype(np.float32)


def audio_22k(wave, sample_rate):
    samples = np.ascontiguousarray(wave, dtype=np.float32).reshape(1, -1)
    if sample_rate == RATE:
        return samples[0]
    frame = av.AudioFrame.from_ndarray(samples, format="fltp", layout="mono")
    frame.sample_rate = sample_rate
    resampler = av.AudioResampler(format="fltp", layout="mono", rate=RATE)
    return np.concatenate([packet.to_ndarray()[0] for packet in resampler.resample(frame) + resampler.resample(None)])


def reference_samples(path):
    resampler = av.AudioResampler(format="fltp", layout="mono", rate=RATE)
    chunks = []
    size = 0
    limit = 30 * RATE
    with av.open(str(path)) as stream:
        for frame in stream.decode(audio=0):
            for packet in resampler.resample(frame):
                audio = packet.to_ndarray()[0][:limit - size]
                chunks.append(audio)
                size += len(audio)
            if size >= limit:
                break
        else:
            chunks.extend(packet.to_ndarray()[0] for packet in resampler.resample(None))
    if not chunks:
        raise ValueError("No audio could be decoded from the reference")
    samples = np.concatenate(chunks)
    if len(samples) < RATE or np.max(np.abs(samples)) < .003:
        raise ValueError("The reference needs at least one second of audible audio")
    return samples


def spectrogram(wave):
    # OpenVoice expects the VITS center=False STFT with reflection padding.
    padding = (FFT_SIZE - HOP) // 2
    padded = np.pad(wave.astype(np.float32, copy=False), padding, mode="reflect")
    frames = np.lib.stride_tricks.sliding_window_view(padded, FFT_SIZE)[::HOP]
    spectrum = np.fft.rfft(frames * WINDOW, axis=-1)
    magnitude = np.sqrt(np.abs(spectrum) ** 2 + 1e-6)
    return np.ascontiguousarray(magnitude.T[None], dtype=np.float32)


class ReferenceVoice:
    def __init__(self, path, base_wave, base_rate):
        options = ort.SessionOptions()
        options.intra_op_num_threads = 3
        options.inter_op_num_threads = 1
        self.encoder = ort.InferenceSession(str(MODELS / "ref_encoder.onnx"), options, providers=["CPUExecutionProvider"])
        self.converter = ort.InferenceSession(str(MODELS / "converter.onnx"), options, providers=["CPUExecutionProvider"])
        self.source = self.embed(audio_22k(base_wave, base_rate))
        self.target = self.embed(reference_samples(path))

    def embed(self, wave):
        frames = np.ascontiguousarray(spectrogram(wave).transpose(0, 2, 1))
        return np.ascontiguousarray(self.encoder.run(None, {"spec": frames})[0][..., None])

    def convert(self, wave, sample_rate):
        audio = audio_22k(wave, sample_rate)
        spec = spectrogram(audio)
        noise = np.random.default_rng(0).standard_normal((1, 192, spec.shape[-1]), dtype=np.float32)
        output = self.converter.run(None, {
            "spec": spec, "noise": noise, "src_se": self.source, "tgt_se": self.target,
        })[0][0, 0]
        if not np.isfinite(output).all() or np.max(np.abs(output)) < .003:
            raise ValueError("Reference conversion returned invalid audio")
        peak = float(np.max(np.abs(output)))
        return output * min(1.0, .94 / peak)


if __name__ == "__main__":
    if REFERENCE.is_file() and not all((MODELS / name).is_file() for name in ("ref_encoder.onnx", "converter.onnx")):
        from huggingface_hub import snapshot_download

        print("Downloading the local OpenVoice V2 voice converter...", flush=True)
        snapshot_download(
            repo_id="moonbox-dev/OpenVoiceV2-ONNX",
            revision="1be2e319a10a88ff2d268eb1ec2977740df729f2",
            allow_patterns=["int8/ref_encoder.onnx", "int8/converter.onnx", "int8/config.json"],
            local_dir=MODELS.parent,
        )
