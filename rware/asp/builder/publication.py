def _hash_regular_file(path: Path, expected: os.stat_result) -> tuple[int, str]:
    flags = os.O_RDONLY
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ArchivePublicationError("archive entry could not be opened safely") from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise ArchivePublicationError("archive entry changed before hashing")

        # Some Windows Python/filesystem combinations report st_dev=st_ino=0.
        # In that case compare the available stable metadata and verify it again
        # on the same open handle after hashing. ASP-B staging is private.
        expected_identity = (expected.st_dev, expected.st_ino, expected.st_size)
        before_identity = (before.st_dev, before.st_ino, before.st_size)
        if expected.st_ino or expected.st_dev:
            if before_identity != expected_identity:
                raise ArchivePublicationError("archive entry changed before hashing")
        elif (
            before.st_size != expected.st_size
            or before.st_mtime_ns != expected.st_mtime_ns
            or before.st_ctime_ns != expected.st_ctime_ns
            or stat.S_IMODE(before.st_mode) != stat.S_IMODE(expected.st_mode)
        ):
            raise ArchivePublicationError("archive entry metadata changed before hashing")

        digest = hashlib.sha256()
        while True:
            block = os.read(descriptor, 1024 * 1024)
            if not block:
                break
            digest.update(block)
        after = os.fstat(descriptor)
        before_signature = (
            before.st_dev, before.st_ino, before.st_size,
            before.st_mtime_ns, before.st_ctime_ns, stat.S_IMODE(before.st_mode),
        )
        after_signature = (
            after.st_dev, after.st_ino, after.st_size,
            after.st_mtime_ns, after.st_ctime_ns, stat.S_IMODE(after.st_mode),
        )
        if before_signature != after_signature:
            raise ArchivePublicationError("archive entry changed while hashing")
        return before.st_size, digest.hexdigest()
    finally:
        os.close(descriptor)
