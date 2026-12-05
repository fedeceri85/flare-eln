from lab.access import can_use_ai


def user_can_use_ai(user):
    """Return whether a user may use the assistant (role or AI capability)."""
    return can_use_ai(user)
