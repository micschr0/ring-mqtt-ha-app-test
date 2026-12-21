# Ring-MQTT fork audit: commit 960b199

Audit date: 2026-12-21. App version: `2026.12.8`.

This document records the package and security review of the pinned Ring-MQTT
fork at `960b199afd02e36aa1d8c4badbde92807a92fe54` (`micschr0/ring-mqtt`). The
separate fork checkout was not modified. The reproducible v6 check is
[`test/fork-tests.sh`](../test/fork-tests.sh).

## Source verification

The fork archive was fetched fresh from GitHub and verified against the pins in
`ring-mqtt/Dockerfile`:

| Check | Result |
| --- | --- |
| Commit | `960b199afd02e36aa1d8c4badbde92807a92fe54` |
| Embedded archive commit (`git get-tar-commit-id`) | `960b199afd02e36aa1d8c4badbde92807a92fe54` |
| Archive SHA-256 (`git -c tar.umask=0002 archive --format=tar FETCH_HEAD`) | `424493a2f6da15ab49fa16db71a26ad05465a8edc040ee3933e7fca41b3b8f14` |
| Dockerfile archive pin | matches |
| Package manager / runtime used for the audit | Node `26.15.1`, npm `11.21.3`; Node `24.23.0` also tested |
| Go used for the audit | `go1.27.5` |

Commands run:

```bash
git init -q fork
git -C fork fetch --depth=1 https://github.com/micschr0/ring-mqtt.git 960b199afd02e36aa1d8c4badbde92807a92fe54
git -C fork rev-parse FETCH_HEAD
git -C fork -c tar.umask=0002 archive --format=tar FETCH_HEAD > fork-source.tar
sha256sum fork-source.tar
git -C fork get-tar-commit-id < fork-source.tar
```

All source-verification commands exited `0`; the commit and archive hash matched
the committed pins.

## Package state

`package.json` is `ring-mqtt@6.0.0`, ESM (`"type": "module"`), with
`package-lock.json` lockfile version `3`. The test script is `node --test`
(`npm test` runs the same command).

Production dependency graph (installed with `npm ci --ignore-scripts`):

- Direct runtime dependencies (15): `@eneris/push-receiver@4.4.0`,
  `body-parser@2.4.0`, `chalk@6.0.1`, `date-fns@4.4.0`, `debug@4.4.3`,
  `express@5.3.0`, `is-online@12.0.2`, `js-yaml@5.5.0`, `json-bigint@1.0.0`,
  `minimist@1.2.8`, `mqtt@5.16.1`, `rxjs@7.8.2`, `undici@8.12.4`,
  `write-file-atomic@8.0.0`, `ws@8.23.1`.
- `ws` is pinned in the lockfile at `8.23.1`; it is both a direct dependency and
  the deduplicated `mqtt@5.16.1` dependency (the previous fix commit was
  `fix(deps): update ws to 8.23.1`).
- `body-parser` is resolved at `2.4.0`, both directly and through
  `express@5.3.0` (deduplicated).
- `aedes@1.2.0` remains a development dependency used by the tests; it is not
  in the production install. The fork's v6 changelog says "Removed aedes"
  although it remains in `devDependencies`.
- Development dependencies declared in `package.json`: `@eslint/js@^10.0.1`,
  `aedes@1.2.0`, `eslint@^10.13.0`, `globals@^17.13.0`. The lockfile currently
  resolves `@eslint/js@10.0.1`, `eslint@10.14.0` and `globals@17.14.0`.
- `npm audit --omit=dev` metadata: 186 production entries, 85 development
  entries, 270 total.

Commands and results:

| Command | Exit | Result |
| --- | --- | --- |
| `npm ci --ignore-scripts` | `0` | Added 270 packages. `npm ci` reported 4 dev-graph findings as a summary. |
| `npm audit --omit=dev` | `0` | `found 0 vulnerabilities` (production graph clean). |
| `npm audit` | `1` | 4 findings, all development-only: `cross-spawn@7.0.6` critical (command/argument injection on Windows), `eslint@10.14.0` moderate and `@eslint/config-array@0.23.5` moderate (via `minimatch`), `minimatch@10.2.6` moderate (ReDoS/glob parsing). All report a fix available. |
| `node --test` (Node `26.15.1`) | `0` | 28 tests total: 27 passed, 0 failed, 1 skipped (browser test without `CHROME_BIN`). |
| `node --test` (Node `24.23.0`) | `0` | Same result: 27 passed, 0 failed, 1 skipped. The Node 24.23.0 linux-x64 tarball was checked against the official `SHASUMS256.txt` hash `2fc22187ff0f84142061112bb34fa8e1f5161172f0735b8aa98ba45917fa2369`. |
| `go test ./...` in `ringstream/` | `0` | `ok ringstream 0.638s` (repeat in script: `ok ringstream 0.292s`). |
| `go vet ./...` in `ringstream/` | `0` | No diagnostics. |

`./test/fork-tests.sh` completed with exit `0` using the Dockerfile pins. It
verifies the archive, runs `npm ci --ignore-scripts`, `npm audit --omit=dev`,
`node --test`, `go test ./...` and `go vet ./...`. It uses the `node`/`npm` on
`PATH`; the browser test is skipped when `CHROME_BIN` is unset.

## Gorilla WebSocket and GO-2026-6278

`ringstream/go.mod` requires `github.com/gorilla/websocket v1.5.3`
(`go list -m github.com/gorilla/websocket` confirms `v1.5.3`).

Official vulnerability record checked on 2026-12-21:
[GO-2026-6278](https://pkg.go.dev/vuln/GO-2026-6278) and its
[OSV/Go vulnerability database JSON](https://vuln.go.dev/ID/GO-2026-6278.json).

- Title: "WITHDRAWN: Gorilla WebSocket Uses Cryptographically Weak PRNG for
  WebSocket Mask Key".
- Published 2026-08-25; withdrawn 2026-12-09.
- Alias: `GHSA-w67g-5rqw-f597`.
- Withdrawal reason: the advisory is an invalid third-party advisory with no
  CVE and inaccurate version bounds; RFC 6455 client masking mitigates proxy
  cache poisoning by untrusted browser scripts rather than Go clients, and Go
  1.20+ seeds `math/rand` per process.

Relevance to this pin: the record's version range listed `v1.5.3`, but the
record is withdrawn and is not an actionable advisory. No pin change is needed.
The build uses Go `1.27.5`, which is newer than Go 1.20. No `govulncheck` run
was part of this audit; use one before future releases if a broader Go module
advisory scan is required.

## Security behavior review

### RTSP credential masking and redaction

- `devices/camera.js:384` builds the published `stream_Source` as
  `rtsp://<host>:8554/<deviceId>_live`; no username or password is included.
- `lib/streamer.js:174-188` passes the RTSP listener credentials to the helper
  through `RING_RTSP_USER` and `RING_RTSP_PASS` environment variables, not
  process arguments, and gives FFmpeg only the media environment
  (`utils.mediaEnvironment()`).
- `devices/camera.js:699` masks camera-info debug output as `<camera_info>`;
  `devices/base-ring-device.js:264-274` uses the supplied masked text in debug
  output instead of raw payloads.
- `test/recording-discovery.test.js:21-52` uses synthetic username/password
  values (including URL-special characters, raw and percent-encoded) and
  asserts that neither appears in the published camera info JSON and that the
  payload carries the credential-free RTSP address.
- `ringstream/auth_test.go` covers the helper boundary: incomplete credentials
  stay loopback-only, a LAN reader needs credentials, publication rights are
  rejected with `403` for a reader URL, unauthenticated `DESCRIBE` returns
  `401` before camera activation, and the FFmpeg child environment contains
  only `PATH`.

### Login timer cleanup

`lib/web-service.js` creates a five-minute `.unref()` timer for each login
attempt (`line 66`), caps concurrent attempts at 16 and rate-limits login
requests. `finishAttempt` (`lines 102-108`) deletes the attempt, clears its
timer and calls `restClient.clearTimeouts()`. The account-submission `finally`
path cleans completed/failed attempts; code submission removes the attempt on
success; `stop()` iterates all attempts and calls `finishAttempt` for each
(`line 190`). The implementation has explicit cleanup paths.

Coverage gap: the fork's tests exercise 2FA attempt independence, persistence,
rate limiting and reauthentication, but do not directly assert timer or
`restClient.clearTimeouts()` cleanup, including the `stop()` loop. Add a
dedicated timer-cleanup test as a follow-up.

### HTTP security headers and cross-site behavior

Observed from a local synthetic `WebService` server at the pinned commit:

- Every response includes `Cache-Control: no-store` and `X-Powered-By: Express`.
- `X-Powered-By` is not disabled.
- No `Content-Security-Policy`, `X-Frame-Options`, `Referrer-Policy`,
  `Permissions-Policy` or `Strict-Transport-Security` header is set by the app.
  The browser test supplies a CSP itself in its fake server response; that is
  not the app's response.
- `POST` without `X-Ring-Mqtt-Login: 1` returns `403`. An `OPTIONS` preflight
  returns `200` with `Allow: POST` and no `Access-Control-Allow-Origin`, so a
  browser cross-origin fetch with the custom header is blocked by CORS. There
  is no explicit `Origin` allowlist check in the service.
- In add-on mode, `ingressAdmin()` requires the Supervisor peer address,
  a 32-hex user id and `system-admin` in `X-Remote-User-Groups`; missing or
  invalid identity returns `403`.

Coverage gaps: existing tests cover ingress admin validation, rejection of
POST without the custom header, per-user rate limiting, independent 2FA
attempts, login persistence and state-file permissions, but do not assert the
absence of `X-Powered-By`, the presence of security headers, or explicit
cross-site `Origin`/preflight rejection. The browser test is skipped without
`CHROME_BIN`.

## Follow-ups (separate fork work, not changed here)

1. Disable Express `X-Powered-By` and add the missing HTTP security headers
   (CSP compatible with the inline login page, `X-Content-Type-Options`,
   `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`), with response
   header tests.
2. Add explicit cross-site/`Origin` and preflight tests; decide whether to
   reject unexpected `Origin` values in direct mode rather than relying only on
   the custom header/CORS behavior.
3. Add a dedicated login timer cleanup test for completion, timeout, failure
   and `stop()`.
4. Update the development dependency graph in a separate fork commit to clear
   the four dev-only audit findings (`cross-spawn`, `minimatch`, `eslint`,
   `@eslint/config-array`), while keeping the production audit at zero.
5. Run the browser test with `CHROME_BIN` and add `test/fork-tests.sh` to CI
   (T2 workflow ownership) with `npm audit --omit=dev` and Go tests.
6. Correct the "Removed aedes" changelog statement or document that `aedes`
   remains a test-only development dependency.
