# Native storage discovery providers

This phase adds native, read-only volume discovery. It is an observation layer, not a functional-role classifier and not an authorization to process files.

## Common contract

`StorageDiscoveryProvider.discover()` returns an immutable `StorageSnapshot` containing:

- provider identifier, platform and architecture;
- volume observations with native identity, access points, filesystem, mount relations and inspection limitations;
- raw mount observations where the platform exposes them;
- completeness and normalized issues.

Every observation reports `role=UNKNOWN` until the versioned platform profile correlates installation, boot, user-environment and service dependencies. Drive letters, mount paths, filesystem labels and device numbers alone never establish PRIMARY or SECONDARY.

## GNU/Linux

`LinuxStorageProvider` reads only the current process mount namespace at `/proc/self/mountinfo`. The parser:

- splits each record at the mandatory `-` separator;
- preserves mount ID, parent ID and major:minor device identity;
- decodes the kernel's octal escapes (including space, tab, newline and backslash);
- retains optional propagation fields, mount options, filesystem type, source and super options;
- rejects malformed records and duplicate mount IDs.

Observations are grouped by major:minor for a first-pass device view, while individual mount records remain available. This is not sufficient to distinguish every bind mount, overlay layer, Btrfs subvolume, namespace alias or virtual device. Device identity is session/namespace scoped. The provider therefore reports PARTIAL and UNKNOWN roles. Pseudo-filesystem recognition is descriptive only.

The provider does not traverse directories, open file contents, mount or unmount anything, inspect raw devices, or modify the system.

## Windows

`WindowsStorageProvider` enumerates volume GUID paths with `FindFirstVolumeW` / `FindNextVolumeW`, resolves mounted access paths with `GetVolumePathNamesForVolumeNameW`, and reads filesystem metadata with `GetVolumeInformationW`. Volume GUIDs are treated as stable native identities for the observed installation.

Enumeration failures and per-volume metadata failures are retained as issues. A volume without an accessible mount path is still represented. This provider does not assign a functional role: subsequent profile phases must correlate the active Windows installation, boot configuration/EFI, user profiles, services and dependent system files before a role can be considered.

The provider does not assign drive letters, mount hidden volumes, parse localized command output, read file contents, or modify volumes.

## Safety invariants and limitations

- Discovery is read-only and limited to documented metadata interfaces.
- No provider infers PRIMARY/SECONDARY from a path, drive letter, filesystem or device number.
- Incomplete enumeration remains incomplete; it cannot authorize the next phase.
- Secondary classification remains unavailable until identity, topology and dependency evidence are complete and non-contradictory.
- This implementation is an initial discovery adapter, not a complete Windows or GNU/Linux platform profile and not an ASP-X execution provider.
- macOS is not supported by this phase.
