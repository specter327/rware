import { createHash } from "node:crypto";

function compareCodePoints(left, right) {
  const a = Array.from(left, character => character.codePointAt(0));
  const b = Array.from(right, character => character.codePointAt(0));
  const length = Math.min(a.length, b.length);
  for (let index = 0; index < length; index += 1) {
    if (a[index] !== b[index]) return a[index] - b[index];
  }
  return a.length - b.length;
}

function canonicalStringify(value) {
  if (value === null || typeof value === "string" || typeof value === "boolean") {
    return JSON.stringify(value);
  }
  if (typeof value === "number") {
    if (!Number.isSafeInteger(value)) {
      throw new TypeError("ASP-CJ1 permits only safe integer numbers");
    }
    return String(value);
  }
  if (Array.isArray(value)) {
    return `[${value.map(canonicalStringify).join(",")}]`;
  }
  if (typeof value === "object") {
    const keys = Object.keys(value).sort(compareCodePoints);
    return `{${keys.map(key => `${JSON.stringify(key)}:${canonicalStringify(value[key])}`).join(",")}}`;
  }
  throw new TypeError(`Unsupported ASP-CJ1 value: ${typeof value}`);
}

function manifestBytes(type, payload) {
  if (Object.hasOwn(payload, "manifest_type") ||
      Object.hasOwn(payload, "canonicalization_profile")) {
    throw new TypeError("ASP-CJ1 discriminator fields are reserved");
  }
  return Buffer.from(canonicalStringify({
    canonicalization_profile: "ASP-CJ1",
    manifest_type: type,
    ...payload,
  }), "utf8");
}

function sha256(bytes) {
  return createHash("sha256").update(bytes).digest("hex");
}

const unicodeProbe = canonicalStringify({ "\u{10000}": 2, "\uE000": 1 });
if (unicodeProbe !== "{\"\uE000\":1,\"\u{10000}\":2}") {
  throw new Error("ASP-CJ1 Unicode code-point ordering mismatch");
}
if (canonicalStringify({ z: 1, a: [true, null, "á"] }) !==
    "{\"a\":[true,null,\"á\"],\"z\":1}") {
  throw new Error("ASP-CJ1 UTF-8/JSON string encoding mismatch");
}
let rejectedUnsafeInteger = false;
try {
  canonicalStringify({ value: Number.MAX_SAFE_INTEGER + 1 });
} catch {
  rejectedUnsafeInteger = true;
}
if (!rejectedUnsafeInteger) throw new Error("ASP-CJ1 accepted an unsafe integer");

const artifactDigestX = "a".repeat(64);
const artifactDigestR = "b".repeat(64);
const createdAt = "2026-12-20T12:00:00.000000Z";

const vectors = [
  {
    name: "ArtifactManifest",
    type: "ASP_ARTIFACT_MANIFEST",
    payload: {
      manifest_schema_version: 1,
      artifact_id: "artifact-x",
      pair_id: "pair-1",
      copy_id: "copy-1",
      artifact_role: "ASP_X",
      asp_version: 1,
      target_platform: "windows",
      target_architecture: "x86_64",
      format_id: "fscryptography-stream",
      format_version: "1",
      metadata_schema_version: 1,
      provider_contract_version: "1",
      profile_id: "windows-profile",
      profile_version: "1",
      fscryptography_version: "1.0",
      crypto_backend: "approved-backend",
      build_tool: "pyinstaller",
      build_environment: "windows-x86_64-native",
      native_build: true,
      created_at: createdAt,
      artifact_size: 1024,
      digest_algorithm: "sha256",
      artifact_digest: artifactDigestX,
    },
    expected: "a7ce9d26f7065707c83df64c0477deb3b318e10d84d555d5cd02166a6f1dc2ca",
  },
  {
    name: "PairManifest",
    type: "ASP_PAIR_MANIFEST",
    payload: {
      manifest_schema_version: 1,
      pair_id: "pair-1",
      copy_id: "copy-1",
      asp_version: 1,
      compatibility_matrix_id: "asp-compatibility",
      compatibility_matrix_version: "1",
      created_at: createdAt,
      artifacts: [
        {
          artifact_id: "artifact-r",
          artifact_role: "ASP_R",
          copy_id: "copy-1",
          asp_version: 1,
          target_platform: "windows",
          target_architecture: "x86_64",
          artifact_size: 1024,
          digest_algorithm: "sha256",
          artifact_digest: artifactDigestR,
        },
        {
          artifact_id: "artifact-x",
          artifact_role: "ASP_X",
          copy_id: "copy-1",
          asp_version: 1,
          target_platform: "windows",
          target_architecture: "x86_64",
          artifact_size: 1024,
          digest_algorithm: "sha256",
          artifact_digest: artifactDigestX,
        },
      ],
    },
    expected: "9501676ce50f297147fe44330981864f40221758f8fd6c705fd64f30dc9c6449",
  },
  {
    name: "ArchiveManifest",
    type: "ASP_ARCHIVE_MANIFEST",
    payload: {
      schema_version: 1,
      pair_id: "pair-1",
      copy_id: "copy-1",
      asp_version: 1,
      entries: [
        { path: "aspr.exe", role: "ASP_R", size: 2048, digest: artifactDigestR },
        { path: "aspx.exe", role: "ASP_X", size: 1024, digest: artifactDigestX },
        { path: "manifests/aspr.json", role: "ASP_R_MANIFEST", size: 512, digest: "d".repeat(64) },
        { path: "manifests/aspx.json", role: "ASP_X_MANIFEST", size: 512, digest: "c".repeat(64) },
        { path: "manifests/pair.json", role: "PAIR_MANIFEST", size: 768, digest: "e".repeat(64) },
      ],
    },
    expected: "5caea071d07e93eb8b0ac154cbc888a881c8c5a75848f9ffbbbfc5d122be0a2f",
  },
];

let failed = false;
for (const vector of vectors) {
  const bytes = manifestBytes(vector.type, vector.payload);
  const actual = sha256(bytes);
  if (actual !== vector.expected) {
    failed = true;
    console.error(`FAIL ${vector.name}: expected ${vector.expected}, received ${actual}`);
  } else {
    console.log(`PASS ${vector.name}: ${actual}`);
  }
}
if (failed) process.exitCode = 1;
else console.log("ASP-CJ1 cross-runtime reference vectors verified.");
