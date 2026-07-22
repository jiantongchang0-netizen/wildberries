from app.db.session import SessionLocal, engine
from app.models.entities import Base
from app.services.demo import seed_demo


def main() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        count = seed_demo(db)
        print(f"Demo fixtures loaded: {count} daily-stat records")


if __name__ == "__main__":
    main()
