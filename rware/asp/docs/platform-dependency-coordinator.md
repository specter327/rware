# ASP platform dependency coordinator

## Purpose

`PlatformDependencyCoordinator` orchestrates the mandatory read-only storage
and dependency providers for one platform assessment. It produces one
`PlatformDependencyAssessment` containing the storage snapshot, normalized
volumes, provider results, evidence, accepted completion receipts, per-volume
authorization decisions, and issues.

The native entry point is:

```python
from rware.asp.providers import native_dependency_coordinator

assessment = native_dependency_coordinator().assess(
    run_id="assessment-identifier",
    profile_id="gnu-linux-v1",
)
```

## Provider sets

The GNU/Linux profile currently runs:

- storage discovery from the current mount namespace;
- system paths and user-profile dependency correlation;
- boot, fstab, crypttab, and kernel command-line inspection;
- systemd service configuration and active swap inspection;
- NSS, PAM, remote identity, and user-profile inspection; and
- remote filesystem, automount, and remote block-device hint inspection.

The Windows profile currently runs:

- volume GUID storage discovery;
- Windows installation, system directory, and profile dependency inspection;
- service, driver, and firmware-mode inspection; and
- BCD, boot partition, partition metadata, and UEFI boot-entry inspection.

Windows partition metadata and UEFI inspection are composed by the Windows boot
provider; they are not independent completion providers in this contract.

## Execution semantics

- Every configured provider is invoked once with the same storage snapshot,
  run ID, profile ID, and timezone-aware observation timestamp.
- A provider exception is captured as an assessment issue. Other providers are
  still invoked so the report remains diagnostically useful.
- Invalid provider return types are treated as provider failures.
- Provider evidence is aggregated without rewriting its outcome, confidence,
  source identity, or limitations.
- Completion receipts are created only by
  `create_provider_completion_receipt`. A receipt is rejected when the result
  is incomplete, has issues, has no evidence, contains inconclusive or
  non-high-confidence evidence, mixes provider identities, or contains
  duplicate evidence identifiers.
- Storage enumeration issues, provider issues, rejected receipts, or missing
  required receipts prevent the overall assessment from being complete.
- Per-volume authorization is evaluated only after all evidence has been
  aggregated, using the existing fail-closed authorization gate.

## Important authorization boundary

The coordinator does not synthesize any of the following:

- negative primary-system-dependency evidence;
- positive data-only evidence;
- stable native identity;
- complete physical or logical storage topology;
- complete volume inspection; or
- evidence that a volume can safely be modified.

Consequently, a successful provider orchestration does not by itself authorize
any volume. The core role classifier still requires explicit, consistent
high-confidence evidence for both primary dependency and data-only status,
plus all structural preconditions. The authorization gate additionally requires
one valid completion receipt from every mandatory provider.

The current native providers remain deliberately incomplete. They do not yet
establish data-only status or complete topology, and their existing limitations
prevent valid completion receipts. The coordinator therefore improves
consistency, observability, and integration without enabling ASP-X assurance
prematurely.

## Result interpretation

- `providers`: one record per configured provider, including its result,
  accepted receipt (if any), or captured exception type.
- `evidences`: normalized storage evidence, provider evidence, and accepted
  completion receipts.
- `issues`: storage/provider issues and rejected completion receipts.
- `authorization_decisions`: one decision for each normalized volume.
- `complete`: true only when storage enumeration and every required provider
  assessment complete without issues and all required receipts are accepted.

A complete coordinator result is an assessment-completeness statement, not
permission to assure every file or volume. Each volume must independently pass
the authorization gate, and each file must independently pass entry
classification.
