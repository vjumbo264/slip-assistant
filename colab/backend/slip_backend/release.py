def release_gpu() -> str:
    """Give the Colab machine back. Returns a short description of what happened."""
    try:
        from google.colab import runtime  # type: ignore
    except Exception:
        return "not running in Colab; nothing to release"
    try:
        runtime.unassign()
        return "colab runtime released"
    except Exception as e:  # pragma: no cover - only inside Colab
        return f"release failed: {type(e).__name__}"
