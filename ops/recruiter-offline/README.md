# Local HTTPS recruiter rehearsal

The rehearsal uses dedicated synthetic data and scripted inference. The standard runtime is started separately. No provider keys, external database, public tunnel, or registry push are needed.

## Build

Build the combined `linux/amd64` image from a source-only copy. Include the committed Python lock, Alembic configuration and migrations, `app`, synthetic engineering documents, the frontend lock and sources, and the files referenced by the rehearsal Dockerfile. The Dockerfile-specific ignore file is a second boundary. Leave secrets, generated output, databases and historical evidence out of the build context.

```sh
docker build --platform linux/amd64 --pull=false -f ops/recruiter-offline/Dockerfile -t maintenance-copilot-rehearsal:local .
```

The dependency installation stages use PyPI and npm. The runtime uses neither. Record the image ID and compare the source inventory on rebuilds. BuildKit provenance and Next.js generated identifiers can vary between builds.

## Isolation and readiness

- Create a unique scratch PostgreSQL container and data volume. Run PostgreSQL with `--network none`, disable TCP listening, and use password authentication over a dedicated Unix-socket volume. Verify the instance, role, database, OID, cluster and marker before applying the existing migrations, Better Auth schema, checkpoint schema and synthetic fixtures.
- Run the combined application with `--network none`, no published ports, no Docker socket, all capabilities dropped and `no-new-privileges` enabled. Give it a read-only database-socket volume at `/run/f32-db` and a separate writable ingress-socket volume at `/run/f32-ingress`. Both app listeners bind loopback. Use a PostgreSQL URI with an empty hostname and `host=/run/f32-db` as the only query parameter for both drivers. Keep the verified `F31_*` database identity and quota inputs and explicitly set `F31_OFFLINE_DEMO=1` and `F32_LOCAL_HTTPS=1`. Set `BETTER_AUTH_URL` and `AUTH_ISSUER` to the same exact HTTPS IPv4 loopback origin. Set `AUTH_JWKS_URL=http://127.0.0.1:13147/api/auth/jwks` and `MAINTENANCE_API_ORIGIN=http://127.0.0.1:18047`. Keep runtime secrets out of the image.
- Start `node /app/reviewer-ingress.mjs` from the same image on a dedicated ingress network. Publish its TLS port exclusively on host `127.0.0.1`. Mount the ingress socket volume read-only with the same non-root UID as the app. The ingress gets no database socket, Docker socket or application secrets. Keep IP forwarding off. The ingress forwards HTTP to a fixed Unix socket, denies upgrades and CONNECT, and never dials an address from a request. Set `F32_HTTPS_ORIGIN` to the same exact origin and `F32_INGRESS_PORT` to the listener port. Mount a private certificate and key as `/run/f32-config/tls.crt` and `tls.key`, and trust the test certificate only in the client used for rehearsal.
- Supply `/run/f32-config/reviewer.json` with `code` (48 random lowercase hex characters), `key` (64 independent random lowercase hex characters), and `expires` (UTC epoch seconds, at most eight hours ahead). Keep it outside the image and protected by filesystem permissions. The gate denies application routes with absent, expired or rotated grants. It issues a Secure/HttpOnly/SameSite reviewer cookie and removes it on successful application sign-out. This is independent of Better Auth and conveys no application role. Rotate the gate key to invalidate all issued reviewer access immediately.
- Mount `/run/f31` read-only and omit `start-enabled` until authorized to run investigations. For the verified synthetic instance only, set its contents to the current scratch marker to enable starts. Remove the file to deny new starts without interrupting recorded decisions. Verify readiness via the app's loopback listener and the independent ingress gate. Keep database-dependent readiness checks off recurring ingress health probes.

For the 512 MB rehearsal, use `--memory 512000000 --memory-swap 512000000 --cpus 0.1` on the app. The TLS ingress and database are separate processes and their memory counts separately. Before any release, verify no network attachment, successful socket-only database access, direct-connection denial, reviewer expiry, independent Better Auth authorization and durable restart behavior on the actual target.
