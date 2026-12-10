"""Leitura de vídeo do SenpAI, independente do motor de IA (TECH_STACK: services/video-engine)."""

from .cancel import Cancelled, CancelToken
from .features import ENVELOPE_VERSION, FeatureError, FeatureKey, decode, encode, file_sha256
from .reader import CANCELADO, COMPLETO, INCOMPLETO, Frame, ReadReport, VideoReader, read_all
from .source import VideoError, VideoMetadata, probe

__all__ = [
    "CANCELADO",
    "COMPLETO",
    "ENVELOPE_VERSION",
    "INCOMPLETO",
    "CancelToken",
    "Cancelled",
    "FeatureError",
    "FeatureKey",
    "Frame",
    "ReadReport",
    "VideoError",
    "VideoMetadata",
    "VideoReader",
    "decode",
    "encode",
    "file_sha256",
    "probe",
    "read_all",
]
