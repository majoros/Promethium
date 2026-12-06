

class PromethiumError(Exception):
    """
    Base exception class for all Promethium errors.

    Use this for unknown or generic errors that don't fit into more specific categories.
    All other Promethium exceptions should inherit from this class.
    """

    log_level: str = "error"

    def __init__(self, message: str, object_name: str, **context):
        super().__init__(message)
        self.object_name = object_name
        self.context = context
        #self.code = ResponseCodes.UNKNOWN_ERROR

class PromethiumValueError(PromethiumError):

    def __init__(self, message: str, object_name: str, **context):
        super().__init__(message, object_name, **context)
        #self.code = ResponseCodes.VALUE_ERROR