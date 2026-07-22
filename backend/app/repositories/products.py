from __future__ import annotations

import math

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Product


class ProductRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def by_nm_id(self, nm_id: int) -> Product | None:
        return self.db.scalar(select(Product).where(Product.nm_id == nm_id))

    def get(self, product_id: int) -> Product | None:
        return self.db.get(Product, product_id)

    def list(
        self,
        *,
        page: int,
        page_size: int,
        ownership_type: str | None = None,
        sort: str = "updated_at",
        direction: str = "desc",
    ) -> tuple[list[Product], int]:
        filters = []
        if ownership_type:
            filters.append(Product.ownership_type == ownership_type)
        total = self.db.scalar(select(func.count(Product.id)).where(*filters)) or 0
        sort_column = {
            "updated_at": Product.updated_at,
            "created_at": Product.created_at,
            "nm_id": Product.nm_id,
            "current_price": Product.current_price,
        }.get(sort, Product.updated_at)
        ordering = sort_column.asc() if direction == "asc" else sort_column.desc()
        rows = self.db.scalars(
            select(Product)
            .where(*filters)
            .order_by(ordering, Product.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return list(rows), total

    def create(self, *, nm_id: int, wb_url: str, ownership_type: str) -> Product:
        product = Product(nm_id=nm_id, wb_url=wb_url, ownership_type=ownership_type)
        self.db.add(product)
        self.db.flush()
        return product


def pages(total: int, page_size: int) -> int:
    return max(1, math.ceil(total / page_size))
