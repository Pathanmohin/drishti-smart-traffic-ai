"""Apple Silicon MPS device selection with automatic CPU fallback."""

import logging

logger = logging.getLogger(__name__)


def select_inference_device(preference: str = "auto") -> str:
    """Select PyTorch inference device ('mps' on Apple Silicon if available, else 'cpu')."""
    normalized = (preference or "auto").strip().lower()
    if normalized == "cpu":
        return "cpu"

    try:
        import torch
    except ImportError:
        logger.warning("PyTorch not installed; falling back to CPU.")
        return "cpu"

    mps_available = bool(
        hasattr(torch.backends, "mps") and torch.backends.mps.is_available()
    )
    if normalized == "mps":
        if mps_available:
            return "mps"
        logger.warning("MPS explicitly requested but unavailable; falling back to CPU.")
        return "cpu"

    # 'auto'
    if mps_available:
        return "mps"
    return "cpu"
