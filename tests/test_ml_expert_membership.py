import pytest

from photolab.ml_expert_membership import run


def test_membership_audit_never_overwrites_existing_output(tmp_path):
    out = tmp_path/'audit.json'; out.write_text('old')
    with pytest.raises(FileExistsError):
        run(None, None, None, None, None, None, None, out)
    assert out.read_text() == 'old'
