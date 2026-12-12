from pathlib import Path
from zipfile import ZipFile

from photolab.artifacts import save_source
from photolab.demo import make_ies
from photolab.identifiers import identify_file
from photolab.parsers import load_photometry
from photolab.storage import photometry_to_data
from photolab.reprocess_zip_trial import archive_links, prepare_group, resolve_archive


def test_zip_trial_verifies_hash_before_parsing(tmp_path):
    content = make_ies('test', 'wide')
    identity = identify_file(content)
    record = {'id': 5, 'sha256': identity.sha256, 'size_bytes': len(content), 'schema': 1,
              'data': photometry_to_data(load_photometry('test.ies', content))}
    archive_path = tmp_path / 'page.zip'
    with ZipFile(archive_path, 'w') as archive:
        archive.writestr('test.ies', content)
    result = prepare_group((str(archive_path), [(record, 'test.ies')]))[0][1]
    assert result['feature'] is not None
    wrong = dict(record, sha256='0' * 64)
    result = prepare_group((str(archive_path), [(wrong, 'test.ies')]))[0][1]
    assert 'integrity' in result['error'].lower()


def test_zip_trial_rejects_archive_outside_root(tmp_path):
    root = tmp_path / 'root'
    root.mkdir()
    outside = tmp_path / 'outside.zip'
    outside.write_bytes(b'')
    assert resolve_archive(root.resolve(), 'batch / ../outside.zip') is None


def test_archive_links_include_import_aliases_when_assets_are_missing():
    class Connection:
        def execute(self, query, params):
            if 'zip_bundle_assets' in query:
                return [(1, 'linked.ies', 'batch / linked.zip')]
            return [(2, 'older.ldt', 'batch / older.zip')]

    links = archive_links(Connection(), [1, 2])
    assert links[1] == [('linked.ies', 'batch / linked.zip')]
    assert links[2] == [('older.ldt', 'batch / older.zip')]
