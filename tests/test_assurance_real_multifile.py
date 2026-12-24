import asyncio

import fscryptography

from rware import assurance as engine_module


def test_real_crypto_round_trip_handles_empty_unicode_and_nested_files(tmp_path):
    nested = tmp_path / "資料"
    nested.mkdir()
    files = [
        tmp_path / "empty.bin",
        tmp_path / "ordinary.txt",
        nested / "résumé-данные.bin",
    ]
    expected = {
        files[0]: b"",
        files[1]: b"ordinary payload" * 257,
        files[2]: bytes(range(256)) * 513,
    }
    for path, payload in expected.items():
        path.write_bytes(payload)

    encoded_key = fscryptography.key.generate()
    with engine_module.AssuranceEngine(key=encoded_key, max_concurrency=2) as engine:
        selected = engine.select_targets([str(path) for path in files], engine.OPERATIONS.ENCRYPT)
        assert set(selected) == {str(path) for path in files}
        encrypted = asyncio.run(engine.insure())

    assert encrypted.status == "completed"
    assert encrypted.successful_files == len(files)
    encrypted_paths = [path.with_name(path.name + ".fscrypt") for path in files]
    assert all(path.is_file() for path in encrypted_paths)
    assert all(not path.exists() for path in files)

    with fscryptography.Manager(encoded_key, suffix="fscrypt") as manager:
        assert all(manager.file.status.verify_encrypted(path) for path in encrypted_paths)

    with engine_module.AssuranceEngine(key=encoded_key, max_concurrency=2) as engine:
        selected = engine.select_targets([str(path) for path in encrypted_paths], engine.OPERATIONS.DECRYPT)
        assert set(selected) == {str(path) for path in encrypted_paths}
        restored = asyncio.run(engine.uninsure())

    assert restored.status == "completed"
    assert restored.successful_files == len(files)
    for path, payload in expected.items():
        assert path.read_bytes() == payload
        assert not path.with_name(path.name + ".fscrypt").exists()
