from datetime import datetime

from app.services import parse_movidesk_actions


def test_parser_separa_acoes_sem_quebras_e_identifica_autores():
    raw = (
        "2 - Ação criada por FLEX SMART em 29/06/2026 18:12Boa noiteSegue no anexo o levantamento feito."
        "-----------------------------"
        "3 - Ação criada por Allan Correa em 30/06/2026 16:14Boa tarde! Perfeito. Recebido."
        "-----------------------------"
        "4 - Ação criada por Allan Correa em 22/07/2026 15:23Retorno de validação - Gestão de Serviços"
    )

    actions = parse_movidesk_actions(raw)

    assert len(actions) == 3
    assert [item.action_number for item in actions] == ["2", "3", "4"]
    assert [item.author for item in actions] == ["FLEX SMART", "Allan Correa", "Allan Correa"]
    assert actions[0].movement_date == datetime(2026, 6, 29, 18, 12)
    assert actions[0].organization == "Flex Smart"
    assert "\n\nSegue" in actions[0].description
    assert "Ação criada por" not in actions[0].description


def test_parser_separa_acao_publica_migrada():
    raw = (
        "3 - Ação criada por Mauricio Guedes em 09/07/2026 23:19"
        "Migração do ticket 100170."
        "Allan Correa07/07/2026 16:39Ação pública 1"
        "Boa tarde, senhores!Conforme alinhado via whatsapp, segue o registro."
        "Att,Allan de Melo CorreaAnalista de SistemasFinder Tecnologia(21) 2700-5000 (5070)"
        "-----------------------------"
    )

    actions = parse_movidesk_actions(raw)

    assert len(actions) == 2
    assert actions[0].author == "Mauricio Guedes"
    assert actions[0].description == "Migração do ticket 100170."
    assert actions[1].action_number == "1"
    assert actions[1].author == "Allan Correa"
    assert actions[1].movement_date == datetime(2026, 7, 7, 16, 39)
    assert actions[1].organization == "Cavaguti"
    assert "Finder Tecnologia" in actions[1].description
