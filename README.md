![Java CI with Maven](https://github.com/mbuechner/ef2so/workflows/Java%20CI%20with%20Maven/badge.svg) [![EF2SO delivery](https://github.com/mbuechner/ef2so/actions/workflows/ef2so.yml/badge.svg)](https://github.com/mbuechner/ef2so/actions/workflows/ef2so.yml)
# EF2SO - An Entity Facts-To-Schema.org Converter
This is an on-demand [Entity Facts](http://www.dnb.de/entityfacts) (EF) to [Schema.org](https://schema.org/) Converter. That means, that the transformation work will be done in the moment of access! URL schema is `http://www.example.org/yourpath/{GND-IDN}`.

*EF2SO at DDBlabs:* https://labs.ddb.de/app/ef2so/118540238
## Entity types
- Supported: `organisation`, `person` and `place`
- *Unsupported*: `family` (due to a lack in Schema.org)

## Workflow
1. Request: http://www.example.org/yourpath/118540238
2. Get data from Entity Facts: http://hub.culturegraph.org/entityfacts/118540238
3. Transform data (JSON-LD to JSON-LD): Transformation ([Mapping](src/main/resources/ef2so_transformation.xml)) is made with [Metafacture](https://github.com/metafacture/metafacture-core)

# Contribution
Thanks to  [Jana Hentschke](https://twitter.com/junicatalo) for providing the conceptual mapping (Entity Facts data model to Schema.org data model).

# Compile & Deploy
1. Clone this repository and install [Amazon Corretto 25 LTS](https://aws.amazon.com/corretto/) and [Maven 3](https://maven.apache.org/).
2. Run `mvn clean verify` in the directory containing `pom.xml`.
3. Deploy `target/ef2so.war` to [Tomcat 11](https://tomcat.apache.org/) running Java 25.
4. Open http://localhost:8080/ef2so/118540238. Deploy the file as `ROOT.war` to serve it at http://localhost:8080/118540238.

## Project reports

GitHub Actions builds and publishes the [Maven project reports](https://mbuechner.github.io/ef2so/) on pushes to `master`. Run `mvn verify site` to generate them locally and open `target/site/index.html`.

# Docker

```sh
docker run --rm --read-only --cap-drop=ALL -p 127.0.0.1:8080:8080 ghcr.io/mbuechner/ef2so/ef2so:verified
```

Build locally with `docker build --platform linux/amd64 -t ef2so .`. Tomcat runs as UID 1001 or an assigned UID in group 0. Mount writable volumes at `/opt/tomcat/{logs,temp,work}` on OpenShift.

EF2SO serves `http://localhost:8080/118540238`. After the processor pool starts, `curl -fsS http://localhost:8080/ready` returns HTTP 200 without contacting Entity Facts. `OPTIONS /` still returns 200 and `GET /` returns 400 for a missing IDN. With `--env "URLPATTERN=/foo/bar/*"`, prefix both the IDN and readiness paths with `/foo/bar`.

## Logging

Application logs go to the console. Set `EF2SO_LOG_LEVEL=DEBUG` for stack traces on upstream failures.

Tomcat writes one JSON record per request to `$CATALINA_BASE/logs/ef2so_access.YYYY-MM-DD.jsonl`. It includes the Unix timestamp in milliseconds, client and connection-peer IPs, method, path, protocol, status, response bytes, duration in microseconds, User-Agent and response encoding. Query strings, cookies and authorization headers are omitted. Logs rotate daily. Set `EF2SO_ACCESS_LOG_MAX_DAYS` to override the 30-day retention, and mount `/opt/tomcat/logs` to keep the files across container replacements.

Use `requestAttributes.requestId` to match a request to any associated console logs. EF2SO generates this ID. Tomcat records an incoming `X-Request-ID` separately under `requestHeaders`. The `failureReason` field distinguishes errors such as `invalid_idn`, `upstream_http`, `upstream_timeout` and `upstream_tls`. Requests rejected by Jersey or Tomcat outside EF2SO's error handling can be counted by HTTP status.

List failed requests with their path, reason and correlation ID.

```sh
jq -c 'select((.statusCode | tonumber) >= 400) |
  {status: (.statusCode | tonumber), path} +
  (.requestAttributes | {requestId, failureReason})' "$CATALINA_BASE"/logs/ef2so_access.*.jsonl
```

Count failures by HTTP status and reason.

```sh
jq -r 'select((.statusCode | tonumber) >= 400) |
  [.statusCode, .requestAttributes.failureReason] | @tsv' "$CATALINA_BASE"/logs/ef2so_access.*.jsonl |
  sort | uniq -c | sort -nr
```

For traffic behind a reverse proxy, set `EF2SO_TRUSTED_PROXY_REGEX` to match only the immediate trusted proxy addresses and configure that proxy to replace untrusted `X-Forwarded-For` values. Without that setting, the client IP is the connection peer.

## Container releases

[Renovate](renovate.json) tracks the three Dockerfile bases and `pom.xml` (no lockfile). Base digests and Docker or Maven patches qualify for auto-merge after `build` and `ef2so / checks` pass against the current `master`. [Minor](https://github.com/mbuechner/ef2so/pull/13) and [major](https://github.com/mbuechner/ef2so/pull/10) upgrades require review. The initial PRs used the self-hosted CLI 45.39.2 (`renovate mbuechner/ef2so`). The Renovate App now checks the repository.

[Digestwerk](.github/workflows/ef2so.yml) publishes `ef2so-<sha>` for each root-context commit, including documentation changes. It builds `candidate-<sha>` from the release and rescans the same digest daily at 08:17 Berlin time. Trivy blocks every CRITICAL and fixable HIGH finding. After HTTP 200 on `/ready`, Cosign signs and verifies the image and CycloneDX attestation before `:verified` moves. Check the run summary for holds even on green runs. The old `ghcr.io/mbuechner/ef2so:latest` and `:tagged` tags are no longer maintained.

### Delivery evidence · 17 December 2026

| Change | Observed result |
|---|---|
| [Initial scan](https://github.com/mbuechner/ef2so/actions/runs/50060994574) and [repeat](https://github.com/mbuechner/ef2so/actions/runs/50061312371) | Same `8a2e9948…`, 14 fixable HIGH findings, [one issue](https://github.com/mbuechner/ef2so/issues/6), no comments. [Updating expat to 2.11.0](https://github.com/mbuechner/ef2so/actions/runs/50061830343) cleared the hold. |
| [Maven base digest only](https://github.com/mbuechner/ef2so/pull/7) | `268b6103…` → `0c2af246…` triggered [one build](https://github.com/mbuechner/ef2so/actions/runs/50062480950). [Rescan](https://github.com/mbuechner/ef2so/actions/runs/50063426301) reused `673efe7b…` with zero builds. |
| [Renovate #9](https://github.com/mbuechner/ef2so/pull/9) → [Git release](https://github.com/mbuechner/ef2so/releases/tag/ef2so-d56bdb2499b56791feb80ccb2d12372d8d1d3e25) → [verified image](https://github.com/mbuechner/ef2so/actions/runs/50063751842) | Jackson Core 3.3.1 and 2.23.1, Logback 1.6.9. Syft found 76 Maven and 144 RPM packages in CycloneDX 1.7. Trivy reported seven MEDIUM findings and no blockers. |
| [Podman replay](proof/rollout.json) | Two blocked scans created one simulated issue and kept local `rolling` on `647e230f…`. Probing `GET /` deliberately failed with 400. Rollback restored HTTP 200 on `/ready` and the pod's `imageID` (`1bcea0e5…`). A retry skipped the withdrawn digest. |

```bash
digest=sha256:647e230f52cc7a52acc6b2b2c0dfaa5b47de7e961b3ae8a8cafebad5e1fbfeaa
image=ghcr.io/mbuechner/ef2so/ef2so@$digest
signer=https://github.com/mbuechner/digestwerk/.github/workflows/delivery.yml@56b281c21174a277294ab227e365f2c596605792
identity=(--certificate-identity "$signer" --certificate-oidc-issuer https://token.actions.githubusercontent.com
          --certificate-github-workflow-repository mbuechner/ef2so)
cosign verify "${identity[@]}" "$image"
cosign verify-attestation "${identity[@]}" --type cyclonedx "$image" >/dev/null
gh run download 50063751842 -p 'evidence-ef2so-*' -D target/evidence  # retained for 30 days
gh workflow run ef2so.yml --ref master                             # maintained release
gh workflow run ef2so.yml --ref master -f digest="$digest"          # historical scan only
```

Replay the two failures with Python 3.10+, Podman on linux/amd64, regctl, Trivy and Cosign 3. The [test](proof/rollout.py) uses current advisories and writes tags only in a disposable local registry.

```bash
git clone https://github.com/mbuechner/digestwerk.git target/digestwerk
git -C target/digestwerk checkout "${signer##*@}"
PYTHONPATH=target/digestwerk python3 proof/rollout.py "$digest" \
  sha256:8a2e99484e6222ba898003388fc0206423293bb967398f6c2ae41d333a8624eb \
  sha256:673efe7bfe8519bfb622d16c692ef7ccf887e7732dcf652d81f5434b530737f9
```

No approved namespace was available. `DIGESTWERK_REGISTRY_ONLY=true` leaves live `rolling`, ImageStream import, Deployment readiness and rollback with OpenShift pod `imageID` untested. For a future [test namespace](https://github.com/mbuechner/digestwerk/blob/56b281c21174a277294ab227e365f2c596605792/openshift/README.md), use service `ef2so`, port 8080, `/ready` and the scoped `EF2SO_OPENSHIFT_KUBECONFIG` secret.

# How to use it on your website?
See [Google's documentation](https://developers.google.com/search/docs/guides/intro-structured-data). It's better to dynamically inject the Schema.org-JSON-LD, than waiting for the service. Google does support that! It's basically:
```html
<script type="application/ld+json">
{
   "@id":"http://d-nb.info/gnd/118540238",
   "@context":"http://schema.org/",
   "@type":"Person",
   "name":"Johann Wolfgang von Goethe",
   "birthDate":"28. August 1749",
   "deathDate":"22. März 1832",
   ...
}
</script>
```

## Link-Element
As far as I know it is **not possible** to use the link element and refer to the Schema.org data.

````html
<link href="http://www.example.org/yourpath/118540238" rel="alternate" type="application/ld+json" />
````
# Performance
First, that depends on your webserver of course! A non-representative benchmark showed that requests to EF2SO are only 33% slower than requests to Entity Facts.

## Benchmark
### Setup
- Virtual Users: 10 (cloud servers located in the USA)
- Entity Facts and EF2SO servers located in Frankfurt, Germany
- Duration 30sec.
- Request rate: up to 150r/sec.

### Results
- EF2SO: avg. 765.58ms
- Entity Facts: avg. 573.25ms

| %   | HTTP Status Code | Service | URL                                                | LoadTime (ms) |
| --- | ---------------- | ------- | -------------------------------------------------- | ------------- |
| 100 | 200              | EF      | https://hub.culturegraph.org/entityfacts/100025250 | 520           |
| 100 | 200              | EF      | https://hub.culturegraph.org/entityfacts/100000193 | 472           |
| 100 | 200              | EF      | https://hub.culturegraph.org/entityfacts/100001394 | 555           |
| 100 | 200              | EF      | https://hub.culturegraph.org/entityfacts/100000355 | 483           |
| 100 | 200              | EF      | https://hub.culturegraph.org/entityfacts/140585524 | 569           |
| 100 | 200              | EF      | https://hub.culturegraph.org/entityfacts/100054102 | 659           |
| 100 | 200              | EF      | https://hub.culturegraph.org/entityfacts/118577182 | 543           |
| 100 | 200              | EF      | https://hub.culturegraph.org/entityfacts/100014704 | 601           |
| 100 | 200              | EF      | https://hub.culturegraph.org/entityfacts/118540238 | 629           |
| 100 | 200              | EF      | https://hub.culturegraph.org/entityfacts/118505556 | 589           |
| 100 | 200              | EF      | https://hub.culturegraph.org/entityfacts/106220063 | 659           |
| 100 | 200              | EF      | https://hub.culturegraph.org/entityfacts/100001467 | 600           |
| 100 | 501              | EF2SO   | https://labs.ddb.de/app/ef2so/118505556            | 719           |
| 100 | 200              | EF2SO   | https://labs.ddb.de/app/ef2so/100000355            | 752           |
| 100 | 501              | EF2SO   | https://labs.ddb.de/app/ef2so/140585524            | 854           |
| 100 | 200              | EF2SO   | https://labs.ddb.de/app/ef2so/100001394            | 777           |
| 100 | 200              | EF2SO   | https://labs.ddb.de/app/ef2so/106220063            | 736           |
| 100 | 200              | EF2SO   | https://labs.ddb.de/app/ef2so/100000193            | 775           |
| 100 | 200              | EF2SO   | https://labs.ddb.de/app/ef2so/118540238            | 673           |
| 100 | 200              | EF2SO   | https://labs.ddb.de/app/ef2so/100054102            | 736           |
| 100 | 200              | EF2SO   | https://labs.ddb.de/app/ef2so/100025250            | 768           |
| 100 | 501              | EF2SO   | https://labs.ddb.de/app/ef2so/118577182            | 811           |
| 100 | 200              | EF2SO   | https://labs.ddb.de/app/ef2so/100001467            | 725           |
| 100 | 200              | EF2SO   | https://labs.ddb.de/app/ef2so/100014704            | 861           |
