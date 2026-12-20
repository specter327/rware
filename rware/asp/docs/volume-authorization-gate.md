# ASP volume authorization gate

## Purpose

The volume authorization gate is the final fail-closed boundary between storage
discovery/classification and any ASP-X assurance operation. Discovery alone
never authorizes a volume.

The gate is implemented by
`rware.asp.core.authorization.classify_volume_for_authorization`. It returns
an immutable `VolumeAuthorizationDecision`; it does not modify a volume,
filesystem, profile, or provider result.

## Required conditions

A volume is authorized only when all of the following are true:

1. The core volume classifier establishes `SECONDARY` from explicit,
   high-confidence, confirmed evidence that the volume has no primary system
   dependency and is data-only.
2. The volume inspection is complete.
3. The native volume identity is stable.
4. The storage topology is complete.
5. Every provider ID supplied in `required_provider_ids` has exactly one
   run-scoped `VOLUME_AUTHORIZATION_ASSESSMENT_COMPLETE` evidence record.
6. Each required provider receipt is `CONFIRMED`, `HIGH` confidence, and
   contains `details.complete = true`.

Missing, failed, inconclusive, low-confidence, duplicate, or contradictory
receipts fail closed. An established primary dependency always denies
authorization. An empty or duplicate required-provider list is rejected.

## Entry-level gate

`entry_is_authorized_for_assurance` returns true only when:

- the volume decision is authorized and classified `SECONDARY`;
- the entry belongs to that exact volume; and
- the entry classification is `ELIGIBLE`.

An `ELIGIBLE` entry on an unknown, primary, or otherwise unauthorized volume
is not in ASP-X scope.

## Current MVP status

The current Windows and GNU/Linux dependency providers do not yet emit the
complete provider receipts required by this gate. Several providers explicitly
report incomplete assessments, and none currently proves a complete data-only
volume classification. Therefore, current native discoveries remain
unauthorized for ASP-X assurance.

This is intentional. The new gate does not infer that a volume is safe merely
because no dependency was found. ASP-X must remain blocked for native volumes
until the relevant platform profile has implemented and validated every
mandatory assessment and can produce the required receipts.

## Scope and limitations

The gate is a policy evaluator over evidence supplied by trusted providers. It
does not itself inspect disks, infer boot dependencies, query services, or
validate files. It does not enable block-device access or raw-sector
operations. ASP continues to operate at file level through fscryptography.

The gate does not replace per-entry classification, runtime stability checks,
licence validation, or explicit execution confirmation. It is one necessary
authorization condition, not a complete assurance workflow.


## Provider completion receipt contract

Provider implementations must use
`rware.asp.providers.create_provider_completion_receipt` to construct a
`VOLUME_AUTHORIZATION_ASSESSMENT_COMPLETE` receipt. The factory rejects a
result unless all of the following hold:

- `DependencyAssessmentResult.complete` is exactly true;
- the result has no issues and contains supporting evidence;
- every evidence record belongs to the requested run and profile;
- all evidence is `CONFIRMED` or `REFUTED` with `HIGH` confidence;
- all evidence originates from exactly one provider; and
- evidence identifiers are unique.

The receipt is run-scoped and records the provider identity, evidence count,
supporting evidence identifiers, primary-volume count, and zero issue count.
It does not itself establish that a volume is secondary. The separate core
classifier still requires explicit negative primary-dependency evidence,
positive data-only evidence, complete volume inspection, stable native
identity, and complete topology.

A provider must not set `complete=True` merely because its own limited scan
finished. It may do so only when every mandatory capability in the selected
platform profile was successfully assessed. Unsupported, unavailable,
ambiguous, or uncorrelated mandatory sources must remain issues or inconclusive
evidence and prevent receipt creation.

## Current implementation boundary

The receipt factory and its rejection tests are implemented. Existing native
Windows and GNU/Linux providers still report incomplete assessments and do not
call the factory. Consequently, this contract does not change current volume
authorization: native volumes remain unauthorized until platform coverage is
actually complete and validated.
