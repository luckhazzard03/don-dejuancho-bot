from datetime import datetime, timedelta

from app.domain.exceptions import ValidationError


class RetryPolicy:
    """Politica centralizada de reintentos."""

    DELAYS = (10, 30, 120, 300)

    def next_retry_at(
        self,
        attempts: int,
        max_attempts: int,
        now: datetime,
    ) -> datetime | None:
        if (
            isinstance(attempts, bool)
            or not isinstance(attempts, int)
            or attempts < 1
            or isinstance(max_attempts, bool)
            or not isinstance(max_attempts, int)
            or max_attempts < 1
        ):
            raise ValidationError("Numero de intentos invalido.")

        if now.utcoffset() is None:
            raise ValidationError("La fecha requiere zona horaria.")

        if attempts >= max_attempts:
            return None

        index = min(attempts - 1, len(self.DELAYS) - 1)

        return now + timedelta(seconds=self.DELAYS[index])
