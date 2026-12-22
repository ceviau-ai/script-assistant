"""What the assistant page, the TD inbox and the library share."""

MAX_TEXT = 2000  # characters of a request or a comment
NO_INDEX = {"functions": [], "types": {}, "objects": {}}


class Refusal(Exception):
    """The page cannot do this now. The message is shown to the user."""

    def __init__(self, message, status=409):
        super().__init__(message)
        self.status = status
