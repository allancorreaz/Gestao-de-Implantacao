import io
from pathlib import Path

from starlette.datastructures import UploadFile

from app import main


def test_anexo_e_armazenado_com_nome_interno_e_hash(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "ATTACHMENTS_DIR", tmp_path)
    upload = UploadFile(filename="evidência teste.pdf", file=io.BytesIO(b"conteudo-do-arquivo"))

    metadata = main._store_ticket_upload(77, upload)

    stored = tmp_path / str(metadata["relative_path"])
    assert stored.exists()
    assert stored.read_bytes() == b"conteudo-do-arquivo"
    assert metadata["original_name"] == "evidência teste.pdf"
    assert metadata["stored_name"] != metadata["original_name"]
    assert len(str(metadata["sha256"])) == 64
