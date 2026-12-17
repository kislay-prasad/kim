# Offline signed conversions

KIM accepts a small data-only package with a numeric multiplier, offset and one required test. There is no script loader, installer hook, URL or delegated permission. Neither this workflow nor the package can add trusted publishers. This is a local import format. No hosted marketplace has been selected.

## Publisher trust

The user configures `skill-publishers.json` in the KIM data directory returned by `get_config_dir()`. It is a JSON object mapping a short publisher name to a standard base64 encoding of its 32-byte Ed25519 public key. Start with an empty object. Verify publisher identity and the key independently before adding a pin. Never put signing keys in KIM. The package cannot supply its own trust anchor. Protect the trust file using local account permissions. Removing the publisher disables its conversions at the next verification, including after a pending approval.

## Format

A UTF-8 `.kimskill` file contains exactly two fields, `manifest` and `signature`. The signature is the base64-encoded Ed25519 signature over the canonical JSON bytes of the manifest. Use `json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf8")`. This example is only the unsigned manifest.

```json
{
  "format": "kim.linear.v1",
  "publisher": "studio",
  "name": "seconds",
  "permissions": [],
  "version": 1,
  "factor": 60,
  "offset": 0,
  "test": [2, 120]
}
```

The package limit is 4096 bytes. Names use 2 to 24 lowercase ASCII letters or digits and begin with a letter. Version, factor and offset are integers with absolute values up to one million. Versions start at one and the factor must be nonzero. The test pair contains integer input and expected output. A passing test verifies one example only. Review the displayed arithmetic for correctness.

## Voice workflow

1. Place a signed package in Documents. Say “Find kimskill files in Documents”.
2. Say “Install skill file one”. Confirm reading the file. Review the publisher, version, formula and permission list.
3. Answer the separate installation prompt. The signed bytes reviewed are the bytes installed. Updates must keep the publisher and increase the installed version. Removing a package clears its local version record.
4. Say “Run skill seconds on 2” and confirm. The expected result is 120. Use “List installed skills” and “Remove skill seconds” for management.

The conversion store is part of KIM’s local SQLite database. Legacy framework skill loading is outside this workflow and does not inherit these guarantees.

## Learning from local examples

A small text or Markdown file can describe an integer conversion with examples like these.

```text
seconds(1) -> 60
seconds(2) -> 120
seconds(3) -> 180
```

Say “Find txt files in Documents”, then “Learn a conversion from file one”. After approval KIM infers the multiplier and offset from two distinct inputs and checks the remaining examples. It needs at least three distinct inputs. It refuses inconsistent examples, multiple function names and fractional coefficients. Matching a few examples does not prove the formula is correct for other inputs.

The second prompt requests permission to create a sibling `.proposal.json` file. The proposal contains a manifest only. It cannot run or install. A trusted publisher must review the formula and embedded test, set its publisher name and version, and sign the manifest separately. KIM never needs the publisher’s private key. A signed package still requires the normal installation approvals.
