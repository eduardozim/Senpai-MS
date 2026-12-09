"""Avaliação multimodal (colisão, Hasuji, Seme, contra-ataque) e invariância de câmera.

``yuko`` e ``camera`` reproduzem o legado; ``measured`` é o modo explícito (#25). Requer numpy.
"""

from .camera import CameraInvarianceEngine
from .measured import (
    CameraAngle,
    Collision,
    Counterattack,
    MultimodalResult,
    Seme,
    camera_framing,
    check_action_with_maai,
    evaluate_multimodal,
    measure_camera_angle,
    measure_collision,
    measure_counterattack,
    measure_hasuji,
    measure_maai_3d,
    measure_posture_with_camera,
    measure_seme,
)
from .yuko import MultimodalYukoDatotsuEngine

__all__ = [
    "CameraAngle",
    "CameraInvarianceEngine",
    "Collision",
    "Counterattack",
    "MultimodalResult",
    "MultimodalYukoDatotsuEngine",
    "Seme",
    "camera_framing",
    "check_action_with_maai",
    "evaluate_multimodal",
    "measure_camera_angle",
    "measure_collision",
    "measure_counterattack",
    "measure_hasuji",
    "measure_maai_3d",
    "measure_posture_with_camera",
    "measure_seme",
]
