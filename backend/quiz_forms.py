def parse_answers(form) -> dict[int, int]:
    """Return only quiz fields containing ASCII decimal question and option numbers."""
    return {
        int(key[1:]): int(value)
        for key, value in form.items()
        if (
            isinstance(key, str) and key.startswith("q")
            and key[1:].isascii() and key[1:].isdecimal()
            and isinstance(value, str) and value.isascii() and value.isdecimal()
        )
    }
