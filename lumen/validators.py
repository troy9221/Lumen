"""Minimal validators compatible with loader.validators.* used in Hikka modules."""

from __future__ import annotations

import typing


class ValidationError(ValueError):
    pass


class Validator:
    def __init__(self, *, _doc: str = ""):
        self._doc = _doc

    def validate(self, value: typing.Any) -> typing.Any:
        return value


class Boolean(Validator):
    def validate(self, value):
        if isinstance(value, bool):
            return value
        if str(value).lower() in {"1", "true", "yes", "on"}:
            return True
        if str(value).lower() in {"0", "false", "no", "off"}:
            return False
        raise ValidationError("Expected boolean")


class Integer(Validator):
    def __init__(self, minimum=None, maximum=None, **kwargs):
        super().__init__(**kwargs)
        self.minimum = minimum
        self.maximum = maximum

    def validate(self, value):
        try:
            number = int(value)
        except (TypeError, ValueError) as exc:
            raise ValidationError("Expected integer") from exc
        if self.minimum is not None and number < self.minimum:
            raise ValidationError(f"Must be >= {self.minimum}")
        if self.maximum is not None and number > self.maximum:
            raise ValidationError(f"Must be <= {self.maximum}")
        return number


class String(Validator):
    def __init__(self, min_len=None, max_len=None, **kwargs):
        super().__init__(**kwargs)
        self.min_len = min_len
        self.max_len = max_len

    def validate(self, value):
        text = str(value)
        if self.min_len is not None and len(text) < self.min_len:
            raise ValidationError("String too short")
        if self.max_len is not None and len(text) > self.max_len:
            raise ValidationError("String too long")
        return text


class Choice(Validator):
    def __init__(self, options, **kwargs):
        super().__init__(**kwargs)
        self.options = list(options)

    def validate(self, value):
        if value not in self.options:
            raise ValidationError(f"Expected one of {self.options}")
        return value


class Series(Validator):
    def __init__(self, validator=None, **kwargs):
        super().__init__(**kwargs)
        self.inner = validator

    def validate(self, value):
        if not isinstance(value, (list, tuple)):
            value = [value]
        if self.inner:
            return [self.inner.validate(item) for item in value]
        return list(value)


class Link(String):
    def validate(self, value):
        text = super().validate(value)
        if not str(text).startswith(("http://", "https://")):
            raise ValidationError("Expected URL")
        return text


class Hidden(String):
    pass


class TelegramID(Validator):
    def validate(self, value):
        try:
            number = int(str(value).strip())
        except (TypeError, ValueError) as exc:
            raise ValidationError("Expected Telegram ID") from exc
        text = str(number)
        if text.startswith("-100"):
            number = int(text[4:])
        elif text.startswith("-"):
            number = int(text[1:])
        if number < 0:
            raise ValidationError("Expected Telegram ID")
        return number


# Aliases used by some modules
Integer = Integer
Boolean = Boolean
