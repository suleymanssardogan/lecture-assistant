from datetime import date

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.db.models import Action, Base, Job, Lecture, Segment


def _sqlite_memory_engine():
    engine = create_engine("sqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_conn, _):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    return engine


def test_lecture_cascade_delete() -> None:
    engine = _sqlite_memory_engine()
    with Session(engine) as db:
        lecture = Lecture(
            title="Veri Yapilari - Hafta 1",
            file_path="/tmp/ders1.mp4",
            file_hash="a" * 64,
            recorded_at=date(2026, 12, 2),
        )
        db.add(lecture)
        db.flush()

        db.add(Job(lecture_id=lecture.id))
        db.add(Segment(lecture_id=lecture.id, order_idx=0, start_sec=0.0, end_sec=3.5, text="Merhaba"))
        db.add(
            Action(
                lecture_id=lecture.id,
                kind="odev",
                text="Odev 1 teslimi",
                due_text="gelecek persembe",
                source_start_sec=1.0,
                source_quote="gelecek persembe teslim",
            )
        )
        db.commit()

        db.delete(lecture)
        db.commit()

        assert db.scalars(select(Job)).all() == []
        assert db.scalars(select(Segment)).all() == []
        assert db.scalars(select(Action)).all() == []
