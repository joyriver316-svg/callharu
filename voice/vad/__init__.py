"""Create a fresh WebRTC voice detector per stream, loading native code on demand."""


def detector(mode=2):
    import webrtcvad
    return webrtcvad.Vad(mode)
