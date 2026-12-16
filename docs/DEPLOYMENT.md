# Deployment

This document describes maintainer operations for [best.reponomics.org](https://best.reponomics.org), hosted on Fly behind Cloudflare. Container images are operational artifacts for that service. For local contributor setup, see [Contributing](../CONTRIBUTING.md).

Both deployment workflows test the application, prepare its data, check the container, deploy it, and verify the public site. Each image includes a database and its validation manifest, criterion catalog, Findings publication, and the matching raw capture compressed as `projects.json.gz` with its original `acquisition.json`. The capture is available through authenticated access to the private image; it is not served by the website or API.

The workflows share one production concurrency group. Both accept deployments only from the default branch and use the `FLY_APP_NAME` and `FLY_API_TOKEN` repository secrets.

See [Maintenance](MAINTENANCE.md) for CI services and required checks.

## Generated criterion catalog

`catalog/` contains generated, Git-ignored inputs for criterion wording and search filters. Run `make setup-catalog` to install the generator dependencies, then `make catalog-refresh` to generate the files from the OpenSSF Best Practices badge repository’s `production` branch. Set `CATALOG_REVISION` to use a specific source commit. `make catalog-check` validates the generated files without network access.

| File | Operational role |
| --- | --- |
| `criteria.json` | Criterion definitions, wording, aliases, categories, and display order used by the application and search index. |
| `source.json` | Source revision and hashes used to validate the catalog and determine whether the search index can be reused. |
| `LICENSE.txt` | Copied source license notice, included and validated with the catalog. |

Deployment images include all three files. The workflow for deploying with captured data restores them from the deployed image. The separate [reviewed Findings catalog](../findings/catalog/README.md) fixes the definitions used by the analyses and is not changed by `make catalog-refresh`.

## Refresh controls

The [refresh workflow](../.github/workflows/refresh.yml) is scheduled daily at 07:23 UTC. By default, it refreshes the search database and recalculates Findings from the same capture.

| Run | Findings selection |
| --- | --- |
| Scheduled | Recalculate unless the repository variable `SCHEDULED_FINDINGS_REFRESH` is `false`. Unset or `true` enables recalculation. |
| Manual | Use the `refresh_findings` checkbox, checked by default, regardless of the repository variable. Uncheck it for a data-only refresh. |

Set the variable under **Settings → Secrets and variables → Actions → Variables**. It is an ordinary configuration variable, not a secret. Set it to `false` to suspend scheduled Findings recalculation while keeping daily data refreshes; delete it or set it to `true` to resume.

A data-only refresh restores the current Findings publication from the deployed image and retains its retrieval and analysis dates. The first deployment must recalculate Findings because there is no publication to restore. A requested recalculation that fails stops deployment; it does not silently fall back to older Findings.

## Deploy application or Findings changes using captured data

Run **Deploy using captured data** from GitHub Actions after merging changes to the default branch. Leave **Recalculate Findings from the deployed capture** unchecked for application changes that should retain the current Findings; check it to run all study implementations from the selected code against the deployed capture.

The workflow identifies the immutable image used by the service Machines and retrieves its capture, database, validation manifest, and catalog. All service Machines must agree on that image. When retaining Findings, it copies the selected publication from the same image. It validates the restored files before building and smoke-testing the new image. A compatible search index is reused; changes to index inputs rebuild it from the restored capture. No assessments are downloaded from the OpenSSF Best Practices badge API.

Reusing a capture preserves its original retrieval interval. Recalculating Findings records a new analysis time against that interval; merely redeploying does not change either date. Retrieval and analysis failures stop deployment and leave the existing site running.

Before this workflow can be used, run the normal refresh workflow once with Findings recalculation enabled to deploy an image containing the compressed capture and database manifest. Older images without those files produce an actionable error; the reuse workflow does not silently download a replacement capture. Adding a study requires registering its runner and publication validation in the analysis pipeline before selecting recalculation.

## Local research data and image retention

Maintainers with Fly access can [download the hosted capture](MAINTENANCE.md#download-the-hosted-snapshot) into a fresh local directory. The download checks the decompressed capture against its recorded checksum and project count, and preserves the acquisition metadata. It uses a temporary, unstarted container to extract files; it does not execute the deployed application.

Current captures remain available through the images used by the deployed Machines. Older registry images may retain earlier captures, databases, and Findings; this repository does not set a maximum age or automatically purge those images. This is private operational storage, separate from GitHub Actions artifacts. Both deployment workflows retain only operational metadata as Actions artifacts for 30 days, without captures, databases, or response-bearing Findings bundles.

## Availability

Production uses two always-running Machines in `iad`, each with one shared CPU and 512 MB RAM. Both serve the same immutable image, including the database and Findings. Rolling deployments update at most one Machine at a time.

The development server (`make serve`) and production service (`make service`) run the same `SearchApplication`. Local development uses a threaded standard-library WSGI server bound to loopback; production uses Waitress with the origin-authentication wrapper. Both use the same request handling, count caches, single concurrent count-computation limit, and 10-second database query deadline. `scripts/query_deadline.py` owns the timeout and SQLite progress handler. Index preparation computes the unfiltered response and project counts with and without empty justifications and stores them in the database's `default_search_counts` table. Offline refresh validation reconciles these totals with the indexed responses before publishing the artifact. Each application instance reads the two prepared rows into a separate cache for its lifetime; startup does not run the aggregate queries or depend on their fitting within an HTTP query deadline.

Filtered counts use a separate 128-entry least-recently-used cache per application instance. Repeated matching queries reuse both response and project totals; restarting either server clears this cache. `make benchmark` calls the database functions directly, so its query timings remain uncached. `make benchmark-http` exercises the application caches through HTTP.

For repeatable metal and Baseline checkbox diagnostics with configurable CPU quotas, a fixed snapshot, and separate page/count measurements, see [Local checkbox timeout diagnostics](TIMEOUT_DIAGNOSTICS.md).

Existing artifacts without prepared totals must pass through `make refresh-index` before starting the updated service. Both deployment workflows already run that step; changes to the index builder fingerprint force older artifacts to rebuild. Missing or malformed totals fail startup with a rebuild instruction rather than triggering an expensive fallback scan.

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

Local image builds require `SNAPSHOT` to identify the capture used by `DATABASE`. `make container-build` validates and compresses that capture before Docker copies it into the image; it refuses mismatched data. Application deployments normally use the GitHub workflow above.

The smoke check does not need the origin secret. Local container checks omit `ORIGIN_URL` and do not require Cloudflare. The repository's deployment credentials are the GitHub Actions secrets `FLY_APP_NAME` and `FLY_API_TOKEN`; the origin secret stays in Cloudflare and Fly.
