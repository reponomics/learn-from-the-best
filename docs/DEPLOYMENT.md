# Deployment

The hosted application runs on Fly behind Cloudflare. The refresh workflow tests the application, prepares its data, checks the container, deploys it, and verifies the public site. Application-only deployments can reuse the existing database, catalog, and Findings publication.

See [continuous integration](CI.md) for application checks, security scanning, coverage reporting, and the pull request workflow.

## Refresh controls

The [refresh workflow](../.github/workflows/refresh.yml) runs daily at 07:23 UTC. By default, it refreshes the search database and recalculates Findings from the same capture.

| Run | Findings selection |
| --- | --- |
| Scheduled | Recalculate unless the repository variable `SCHEDULED_FINDINGS_REFRESH` is `false`. Unset or `true` enables recalculation. |
| Manual | Use the `refresh_findings` checkbox, checked by default, regardless of the repository variable. Uncheck it for a data-only refresh. |

Set the variable under **Settings → Secrets and variables → Actions → Variables**. It is an ordinary configuration variable, not a secret. Set it to `false` to suspend scheduled Findings recalculation while keeping daily data refreshes; delete it or set it to `true` to resume.

A data-only refresh restores the current Findings publication from the deployed image and retains its retrieval and analysis dates. The first deployment must recalculate Findings because there is no publication to restore. A requested recalculation that fails stops deployment; it does not silently fall back to older Findings.

## Availability

Production uses two always-running Machines in `iad`, each with one shared CPU and 512 MB RAM. Both serve the same immutable image, including the database and Findings. Rolling deployments update at most one Machine at a time.

Machine count is managed by Fly's scaling state. To establish this configuration, run `fly scale count 2 --region iad --app APP_NAME`. Subsequent deployments preserve that count, and the deployment targets enable Fly's default redundancy when creating Machines. `min_machines_running = 2` does not create Machines; it sets the minimum to retain if autostop is enabled later. Autostop is currently disabled.

After deployment, check that both Machines are started, have passing health checks, and report the same image digest. A rolling data refresh briefly serves old and new captures concurrently. Keeping both Machines in one region provides redundancy for individual Machine failures, not a regional outage.

## Origin authentication

Cloudflare must overwrite the `X-Origin-Verify` request header with a randomly generated secret for requests to the application's public hostname. Use a Request Header Transform Rule with the `set` operation and an exact hostname match. Use Full (strict) TLS between Cloudflare and Fly.

Store the matching value as the Fly secret `ORIGIN_VERIFY_SECRET`. It must contain 32–256 URL-safe ASCII characters; `secrets.token_urlsafe(32)` generates a suitable value. Keep it out of source control, container images, command output, and browser code. Cloudflare administrators who can read the transform rule can read this credential.

The Fly configuration sets `REQUIRE_ORIGIN_AUTH=1`. The service refuses to start without a valid secret and rejects unauthenticated application requests with HTTP 403. The local service permits requests without a secret when authentication is not required.

Only exact `GET` and `HEAD` requests to `/healthz` are exempt, so Fly can check the running service. This endpoint returns health status, not application data. The origin remains network-reachable; the authentication check protects application access.

Configure the Cloudflare rule and stage the matching Fly secret before deploying the guarded application. For rotation, coordinate both values: a mismatch rejects public requests until they agree. Deployments must retain the guard and the required-authentication setting.

## Deployment checks

The workflow's public smoke check runs through Cloudflare and compares the deployed application with the database, catalog, and Findings prepared for that deployment. It also checks that the direct Fly origin allows health probes but rejects application requests, including requests with the public hostname in the `Host` header.

For a manual deployment, run the same checks against its matching local artifacts:

```sh
make smoke BASE_URL=https://PUBLIC_HOSTNAME ORIGIN_URL=https://FLY_APP_NAME.fly.dev
```

The smoke check does not need the origin secret. Local container checks omit `ORIGIN_URL` and do not require Cloudflare. The repository's deployment credentials are the GitHub Actions secrets `FLY_APP_NAME` and `FLY_API_TOKEN`; the origin secret stays in Cloudflare and Fly.
