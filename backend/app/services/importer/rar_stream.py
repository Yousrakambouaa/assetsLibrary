"""One 7-Zip decoder, bounded stdout slices, and no extractor filesystem writes."""

import os
import subprocess
import tempfile
import time
import zlib
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Timer

import rarfile

from app.services.importer.exceptions import ArchiveImportError, ExtractionUnavailableError, ImportTimeoutError
from app.services.importer.validation import CHUNK_SIZE, ExtractionBudget


@contextmanager
def rar_stream(executable: Path, archive_path: Path, budget: ExtractionBudget, *, include_list: Path | None = None, format_name: str | None = None):
    """7-Zip's RAR handlers emit selected file bytes in archive item order.

    Decode all selected items together so solid dictionaries are reused instead
    of restarting the solid block for every item. No archive member is passed
    as a command argument, and no archive-controlled path is extracted to disk.
    """
    budget.check_time()
    arguments = [str(executable), "x", "-so", "-y", "-bd", "-bb0", "-bso0", "-bse0", "-spd", "-ssc", "-scsUTF-8"]
    if format_name is not None:
        arguments.append(f"-t{format_name}")
    if include_list is not None:
        arguments.append(f"-i@{include_list}")
    arguments.extend(["--", str(archive_path)])
    try:
        process = subprocess.Popen(
            arguments, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            shell=False, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except OSError:
        raise ExtractionUnavailableError("Unable to start 7-Zip. Check SEVEN_ZIP_PATH.") from None
    timed_out = Event()

    def expire():
        timed_out.set()
        try:
            process.kill()
        except OSError:
            pass

    timer = Timer(max(0.001, budget.deadline - time.monotonic()), expire)
    timer.daemon = True
    timer.start()
    try:
        yield process.stdout
        code = process.wait()
        if timed_out.is_set():
            raise ImportTimeoutError("RAR extraction exceeded its configured processing time limit. Increase IMPORT_EXTRACTION_TIMEOUT_SECONDS if needed.")
        if code != 0:
            raise ArchiveImportError("RAR extraction failed; the archive is corrupt or unsupported by 7-Zip.")
        budget.check_time()
    except Exception:
        if timed_out.is_set():
            raise ImportTimeoutError("RAR extraction exceeded its configured processing time limit. Increase IMPORT_EXTRACTION_TIMEOUT_SECONDS if needed.") from None
        raise
    finally:
        timer.cancel()
        if process.poll() is None:
            process.kill()
        process.wait()
        process.stdout.close()
        timer.join()


class _MemberReader:
    """Expose exactly one validated item's bytes from concatenated stdout."""

    def __init__(self, source, info):
        self.source, self.remaining = source, info.file_size
        self.crc = 0
        self.blake = rarfile.Blake2SP() if getattr(info, "blake2sp_hash", None) is not None else None

    def read(self, size: int = CHUNK_SIZE) -> bytes:
        if self.remaining == 0:
            return b""
        if size < 0:
            size = CHUNK_SIZE
        chunk = self.source.read(min(size, self.remaining, CHUNK_SIZE))
        self.remaining -= len(chunk)
        self.crc = zlib.crc32(chunk, self.crc)
        if self.blake is not None:
            self.blake.update(chunk)
        return chunk

    def verify(self, info) -> None:
        if self.remaining or (info.CRC is not None and self.crc != info.CRC) or (
            self.blake is not None and self.blake.digest() != info.blake2sp_hash
        ):
            raise ArchiveImportError("RAR member content or order does not match its validated archive metadata.")


def extract_rar_plan(executable: Path, archive_path: Path, plan, storage, prefix: str,
                     budget: ExtractionBudget, written_keys: list[str], *, selected: bool) -> None:
    if not plan:
        budget.check_time()
        return
    # File selection for archived Unity projects uses a UTF-8 list rather than
    # thousands of command arguments. All names were validated before this call;
    # control characters/newlines, wildcards and links are already rejected.
    with tempfile.TemporaryDirectory(prefix="arca-rar-selection-") as temporary:
        include_list = None
        if selected:
            include_list = Path(temporary) / "members.txt"
            include_list.write_text("".join(info.filename + "\n" for _, info in plan), encoding="utf-8")
        with archive_path.open("rb") as archive_header:
            format_name = "Rar5" if archive_header.read(8) == rarfile.RAR5_ID else "Rar"
        with rar_stream(executable, archive_path, budget, include_list=include_list, format_name=format_name) as source:
            for key, info in plan:
                member = _MemberReader(source, info)
                with tempfile.TemporaryFile("w+b") as staged:
                    budget.copy_member(member, staged, info.file_size)
                    member.verify(info)
                    staged.seek(0)
                    written_keys.append(storage.save(f"{prefix}/{key}", staged))
                budget.check_time()
            # Extra output means metadata disagreement, unexpected members or
            # decompression beyond the plan. Read only one byte, then abort.
            if source.read(1):
                raise ArchiveImportError("RAR output exceeds its validated extraction plan.")
            budget.check_time()
