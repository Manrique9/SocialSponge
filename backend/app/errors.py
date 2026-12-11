from fastapi import HTTPException


def field_error(field: str, msg: str, status: int = 422) -> HTTPException:
    """Same shape FastAPI uses for validation errors, so the app maps every failure uniformly."""
    return HTTPException(status, detail=[{"loc": ["body", field], "msg": msg, "type": "value_error"}])
