class AppError(Exception):
    """A problem with a message that is safe and useful to show to the user."""


class InputError(AppError):
    """The user's document or backlog can't be used."""


class EngineError(AppError):
    """The AI step failed."""
