import re

class PIIGuard:
    """Находит телефоны и ИНН в тексте перед отправкой в LLM, нормализует их и меняет на метки."""

    PHONE_RE = re.compile(r"(?:\+7|8|7)[\s\-\(\)]*\d{3}[\s\-\(\)]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}")
    INN_RE = re.compile(r"(?<!\d)(\d{10}|\d{12})(?!\d)")

    @staticmethod
    def normalize_phone(raw_phone: str) -> str:
        digits = re.sub(r"\D", "", str(raw_phone))
        if len(digits) == 11 and digits.startswith("7"):
            digits = "8" + digits[1:]
        return digits

    def mask_text(self, text: str, vault: dict[str, str] | None = None) -> tuple[str, dict[str, str]]:
        """Заменяет реальные телефоны и ИНН на безопасные метки [PHONE_N] и [INN_N]."""
        vault = dict(vault or {})

        def _replace_phone(match: re.Match) -> str:
            clean = self.normalize_phone(match.group(0))
            for token, val in vault.items():
                if val == clean:
                    return token
            idx = sum(1 for k in vault if k.startswith("[PHONE_")) + 1
            token = f"[PHONE_{idx}]"
            vault[token] = clean
            return token

        masked = self.PHONE_RE.sub(_replace_phone, text)

        def _replace_inn(match: re.Match) -> str:
            clean = match.group(1)
            for token, val in vault.items():
                if val == clean:
                    return token
            idx = sum(1 for k in vault if k.startswith("[INN_")) + 1
            token = f"[INN_{idx}]"
            vault[token] = clean
            return token

        masked = self.INN_RE.sub(_replace_inn, masked)
        return masked, vault

    @staticmethod
    def unmask_text(text: str | None, vault: dict[str, str]) -> str | None:
        """Возвращает реальные телефон и ИНН по меткам (для локального сохранения или финального ответа человеку)."""
        if not text:
            return text
        result = str(text)
        for token, real_val in vault.items():
            if token in result:
                result = result.replace(token, real_val)
        return result
