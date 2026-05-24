class BusinessRuleError(Exception):
    def __init__(
        self,
        *,
        code: str,
        safe_detail: str,
        http_status: int = 422,
        retryable: bool = False,
        user_action_required: bool = False,
    ) -> None:
        self.code = code
        self.safe_detail = safe_detail
        self.http_status = http_status
        self.retryable = retryable
        self.user_action_required = user_action_required
        super().__init__(safe_detail)


class OcrProviderError(Exception):
    def __init__(self, *, code: str, safe_detail: str) -> None:
        self.code = code
        self.safe_detail = safe_detail
        super().__init__(safe_detail)


class AdresProviderError(Exception):
    def __init__(self, *, code: str, safe_detail: str) -> None:
        self.code = code
        self.safe_detail = safe_detail
        super().__init__(safe_detail)


class RethusProviderError(Exception):
    def __init__(self, *, code: str, safe_detail: str) -> None:
        self.code = code
        self.safe_detail = safe_detail
        super().__init__(safe_detail)


class VerificationChallengeError(Exception):
    def __init__(self, *, code: str, safe_detail: str) -> None:
        self.code = code
        self.safe_detail = safe_detail
        super().__init__(safe_detail)


class VerificationChallengeConfigurationError(Exception):
    def __init__(self, *, code: str, safe_detail: str) -> None:
        self.code = code
        self.safe_detail = safe_detail
        super().__init__(safe_detail)
