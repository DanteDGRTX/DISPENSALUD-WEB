class ExtractionError(Exception):
    def __init__(self, code, message, status=400, *, retryable=False):
        super().__init__(code)
        self.code, self.message, self.status = code, message, status
        self.retryable = retryable
