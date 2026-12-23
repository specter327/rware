# GNU/Linux remote storage dependency evidence

## MVP implementation

`LinuxRemoteStorageDependencyProvider` performs a bounded, read-only assessment of information already exposed by the current mount namespace and local configuration.

It detects:
- Network filesystem mounts such as NFS, CIFS/SMB, 9p, Ceph, GlusterFS, AFS, SSHFS and virtiofs.
- `autofs` mounts.
- Local `/etc/auto.master` declarations that reference LDAP, NIS, SSSD or host-based maps.
- Conservative sysfs path hints for iSCSI, NBD, RBD, NVMe-oF and Fibre Channel backing devices.

The provider emits one run-level inconclusive evidence record. It does not claim that a remote mount is a local primary volume, does not infer that any local volume is data-only, and always returns `complete=False`.

## Deliberate MVP limits

- No network connections, DNS resolution, LDAP/NIS/SSSD queries or remote automount map lookups.
- No mount, unmount, device activation or configuration changes.
- No raw block-device access.
- Sysfs path matching is a hint only; it does not prove the complete block-device topology.
- Network interfaces, network namespaces, resolver configuration, service dependencies, failover and remote endpoint availability are not evaluated.
- The provider does not authorize a volume for ASP-X processing. Unresolved dependencies remain UNKNOWN.

The purpose is to prevent a remote filesystem or automount dependency from being mistaken for an ordinary local data volume. Further network dependency analysis is outside the MVP until a concrete supported deployment requires it.
