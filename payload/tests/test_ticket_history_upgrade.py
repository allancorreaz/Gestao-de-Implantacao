from datetime import datetime

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Project, Ticket, TicketMovement
from app.services import rebuild_imported_ticket_history


def test_reprocessamento_preserva_movimento_manual_e_define_abertura():
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)

    with Session() as db:
        project = Project(name="Implantação", client_name="Cavaguti", provider_name="Flex Smart")
        db.add(project)
        db.flush()
        ticket = Ticket(
            project_id=project.id,
            ticket_number="100210",
            title="Formação de Preço",
            status="EM_ATENDIMENTO",
            waiting_on="FLEX_SMART",
            actions_snapshot=(
                "2 - Ação criada por FLEX SMART em 08/07/2026 11:06Boa noiteSegue no anexo o levantamento."
                "-----------------------------"
                "3 - Ação criada por Allan Correa em 10/07/2026 08:55Bom dia, senhores!Já recebido."
            ),
        )
        db.add(ticket)
        db.flush()
        db.add(TicketMovement(
            ticket_id=ticket.id,
            movement_date=datetime(2026, 7, 22, 10, 0),
            author="Administrador",
            organization="Cavaguti",
            movement_type="ATUALIZACAO",
            description="Registro manual que deve permanecer.",
            source_origin="MANUAL",
        ))
        db.add(TicketMovement(
            ticket_id=ticket.id,
            movement_date=datetime(2026, 7, 22, 10, 1),
            author="Implantação",
            organization="Flex Smart",
            movement_type="IMPORTACAO_MOVIDESK",
            description="Texto antigo compactado.",
            source_origin="MOVIDESK_EXCEL",
        ))
        db.commit()

        count = rebuild_imported_ticket_history(db, ticket)
        db.commit()

        rows = db.scalars(
            select(TicketMovement).where(TicketMovement.ticket_id == ticket.id).order_by(TicketMovement.movement_date)
        ).all()
        assert count == 2
        assert len(rows) == 3
        assert sum(1 for row in rows if row.source_origin == "MANUAL") == 1
        assert sum(1 for row in rows if row.source_origin == "MOVIDESK_REPROCESSADO") == 2
        assert ticket.opened_at == datetime(2026, 7, 8, 11, 6)
        assert ticket.actions_parser_version == 2
        assert rows[0].author == "FLEX SMART"
        assert rows[1].author == "Allan Correa"
