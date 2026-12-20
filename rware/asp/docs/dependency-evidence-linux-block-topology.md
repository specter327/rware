# Linux block topology evidence

## Provider

`LinuxBlockTopologyDependencyProvider` inspects the current mount snapshot and
correlates mounted major:minor identities with `/sys/dev/block`. It follows
partition-parent relationships and the sysfs `slaves` and `holders` graph,
collecting bounded metadata for each discovered block node. Loop backing-file references are detected but deliberately leave the assessment incomplete until the backing file can be correlated with its filesystem volume:

- device identity and kernel block-device name;
- partition number and size in 512-byte sectors;
- logical block size when exposed;
- device-mapper UUID/name, MD RAID level and loop backing-file metadata;
- slave, holder and partition-parent relationships.

Traversal is read-only, bounded by node and depth limits, constrained to the
resolved sysfs device tree, and rechecks graph-defining attributes after
enumeration to detect topology changes.

## Evidence semantics

For a resolved local block graph, the provider emits
`VOLUME_BLOCK_TOPOLOGY_ASSESSED` with confirmed high-confidence evidence.
Recognized pseudo-filesystems and remote/non-block filesystems receive
`VOLUME_BLOCK_BACKING_NOT_APPLICABLE_ASSESSED`; this only describes the
observed filesystem class and does not imply that its underlying storage is
independent of the host.

For Btrfs, direct filesystem-device mapping is delegated only when
the coordinator supplies matching, confirmed high-confidence evidence from
`LinuxBtrfsDependencyProvider` for every Btrfs mount. The block provider then
resolves the sysfs graph for every reported member device and emits
`VOLUME_BLOCK_TOPOLOGY_DELEGATED_ASSESSED` only if all member graphs are
complete. The Btrfs provider separately reports mounted-subvolume identity and
observed containment/snapshot relationships; those are filesystem-internal
relationships, not block-device parent relationships. Btrfs chunk allocation
profiles remain outside this assessment.

For OverlayFS, direct sysfs traversal is delegated only when the
coordinator supplies matching, confirmed high-confidence evidence from
`LinuxOverlayStorageDependencyProvider` for every overlay mount and a complete
overlay scan receipt. In that case the provider emits
`VOLUME_BLOCK_TOPOLOGY_DELEGATED_ASSESSED`, recording the backing volume IDs;
those backing volumes are still assessed independently by this provider.
Without the complete overlay evidence, OverlayFS remains inconclusive.

Unresolved device identities, missing sysfs nodes, inaccessible attributes,
unavailable relationship directories, invalid metadata, or topology changes
produce inconclusive evidence and issues. The provider never emits
`VOLUME_PRIMARY_DEPENDENCY_ASSESSED`, `VOLUME_DATA_ONLY_ASSESSED`, or a
negative dependency claim.

A completion receipt can be created only when every observed volume has been
accounted for and every emitted assessment is confirmed at high confidence.
The coordinator treats this receipt as completion of the block-topology
capability only; it is not a volume authorization.

## Limits

The provider does not read block sectors, filesystem contents, encryption
keys, or remote services. It does not mount, unlock, activate, deactivate, or
modify devices. Sysfs topology alone does not establish:

- filesystem-internal structures, Btrfs/ZFS/bcachefs multi-device layouts,
  Btrfs device membership and mounted-subvolume relationships that have not been resolved by the dedicated provider;
- complete firmware, controller, bus, hypervisor or remote-service dependencies;
- whether a volume contains only user data;
- absence of operating-system, boot, authentication, service or user-profile
  dependencies.

Unknown filesystem layers, Btrfs/ZFS/bcachefs topology, unresolved loop backing files and missing sysfs correlations remain inconclusive.
No volume becomes `SECONDARY` from this provider alone.
