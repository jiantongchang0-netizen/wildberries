from __future__ import annotations

import os

from cryptography.fernet import Fernet
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.security import decrypt_token, encrypt_token
from app.db.session import SessionLocal
from app.models import SellerAccount


def main() -> int:
    current = get_settings()
    new_key = os.getenv("NEW_TOKEN_ENCRYPTION_KEY", "")
    if not new_key:
        raise SystemExit("NEW_TOKEN_ENCRYPTION_KEY is required")
    try:
        Fernet(new_key.encode())
    except ValueError as exc:
        raise SystemExit("NEW_TOKEN_ENCRYPTION_KEY is not a valid Fernet key") from exc
    replacement = Settings(**{**current.model_dump(), "token_encryption_key": new_key})
    with SessionLocal() as db:
        accounts = list(db.scalars(select(SellerAccount).order_by(SellerAccount.id)).all())
        plaintext = [decrypt_token(account.token_reference, current) for account in accounts]
        for account, token in zip(accounts, plaintext, strict=True):
            account.token_reference = encrypt_token(token, replacement)
        db.commit()
    print(f"Re-encrypted {len(accounts)} account token reference(s); no token values were output")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
