# WorkHive release versioning

WorkHive identifies a production release with two complementary values:

- `APP_VERSION`: the reviewed semantic version, such as `1.1.0`;
- `GIT_SHA`: the immutable Git commit used to build the images.

`VERSION` at the repository root is the release-version source of truth. The
frontend package version and backend default must match it; CI tests reject
drift between those files.

For deployment, security boundaries, verification, and rollback, read the
[production delivery guide](PRODUCTION_DELIVERY_GUIDE.md).

## Semantic version rules

WorkHive follows `MAJOR.MINOR.PATCH`:

- increment `MAJOR` for an incompatible API or workflow change;
- increment `MINOR` for a backward-compatible feature;
- increment `PATCH` for a backward-compatible correction.

Do not increment the release version for every commit. The SHA distinguishes
builds made between reviewed releases.

## Build metadata

Build systems must read the version and revision without editing source files:

```bash
APP_VERSION="$(tr -d '[:space:]' < VERSION)"
GIT_SHA="$(git rev-parse HEAD)"
```

They are passed as Docker build arguments:

```bash
APP_VERSION="$APP_VERSION" \
GIT_SHA="$GIT_SHA" \
docker compose --env-file .env build backend frontend
```

The backend publishes sanitized metadata at `/health`. The frontend displays a
compact label at the bottom of the expanded sidebar. Only a valid semantic
version and the first 12 hexadecimal SHA characters are exposed; malformed
values become safe development or `unknown` fallbacks.

## Updating version metadata

1. Choose the required SemVer increment.
2. Run `pnpm release:prepare X.Y.Z` from the repository root. It validates the
   requested semantic version and updates `VERSION`, `frontend/package.json`,
   the backend `APP_VERSION` default, and Docker/Compose version defaults in
   one focused change. Run `pnpm release:verify` before committing to prove
   that every source still agrees with `VERSION`.
3. Run backend and frontend tests, typecheck, lint, build, React Doctor, and
   security checks.
4. Merge the reviewed pull request.
5. Northflank deploys the selected commit from `main`; Git tags are not part of
   the production flow. GitHub Actions remain limited to CI, security, and
   quality checks.
