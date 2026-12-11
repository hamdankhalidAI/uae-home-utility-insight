"""Errors whose messages are safe and useful to show to the user."""


class InsightError(ValueError):
    """A problem the user can act on. The API returns its message verbatim.

    Any other exception is treated as a bug: it is logged, and the user sees a
    generic message instead of internal details.
    """
