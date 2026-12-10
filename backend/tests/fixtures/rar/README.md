# Real RAR fixtures

These small fixtures are copied without modification from the `v4.5` release of
[markokr/rarfile](https://github.com/markokr/rarfile/tree/v4.5/test/files).
The upstream copyright and license are included in `LICENSE`.

- `rar3-subdirs.rar`, `rar5-subdirs.rar`: directories, spaces and Unicode names.
- `rar5-solid.rar`: solid RAR compression.
- `rar5-symlink-win.rar`: Windows symlinks and junctions (must be rejected).
- `rar5-hlink.rar`: hard links and file redirections (must be rejected).
- `rar5-psw.rar`, `rar3-comment-hpsw.rar`: encrypted data and encrypted headers.
- `rar3-vols.part1.rar`: incomplete multi-volume input (must be rejected).

Tests never run the contents of these archives. The optional 7-Zip backend only
streams validated ordinary members to the importer's controlled staging files.
