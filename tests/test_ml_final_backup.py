import hashlib
import json

from photolab.ml_final_backup import verify_backup


def test_backup_verifier_checks_every_file(tmp_path):
    payload=tmp_path/"bundle"/"weights.bin"
    payload.parent.mkdir()
    payload.write_bytes(b"artifact")
    manifest={"files":[{"path":"bundle/weights.bin","bytes":8,
                        "sha256":hashlib.sha256(b"artifact").hexdigest()}]}
    manifest["frozen_retrieval_model"]={"sha256_matches_index_manifest":True}
    (tmp_path/"backup_manifest.json").write_text(json.dumps(manifest),encoding="utf-8")
    assert verify_backup(tmp_path)==(True,[])
    payload.write_bytes(b"changed")
    valid,errors=verify_backup(tmp_path)
    assert not valid and errors==["checksum mismatch: bundle/weights.bin"]
