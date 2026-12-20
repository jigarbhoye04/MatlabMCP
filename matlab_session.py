def select_shared_matlab_session(
    names: tuple[str, ...], requested_name: str | None
) -> str:
    """Return the one shared session this server may attach to."""
    if not names:
        raise ValueError(
            "No shared MATLAB sessions found. Run matlab.engine.shareEngine in MATLAB first."
        )
    if requested_name is not None:
        if requested_name not in names:
            raise ValueError(f"No shared MATLAB session named {requested_name!r}.")
        return requested_name
    if len(names) != 1:
        raise ValueError(
            f"Multiple shared MATLAB sessions found: {', '.join(names)}. "
            "Use --matlab-session NAME to select one."
        )
    return names[0]
