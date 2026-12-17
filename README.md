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
docker build --platform linux/amd64 -t ef2so .
docker run --rm --read-only --cap-drop=ALL -p 127.0.0.1:8080:8080 ef2so
```

EF2SO serves `http://localhost:8080/118540238`. After the processor pool starts, `curl -fsS http://localhost:8080/ready` returns HTTP 200 without contacting Entity Facts. `OPTIONS /` still returns 200 and `GET /` returns 400 for a missing IDN. With `--env "URLPATTERN=/foo/bar/*"`, prefix both the IDN and readiness paths with `/foo/bar`. Tomcat runs as UID 1001 or an assigned UID in group 0. Mount writable volumes at `/opt/tomcat/{logs,temp,work}` on OpenShift.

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

[Renovate](renovate.json) maintains all three base digests and Maven versions in `pom.xml` (no lockfile). Docker digests and patches and Maven patches can merge after `build` and `ef2so / checks` pass. Major upgrades require review.

The [Digestwerk caller](.github/workflows/ef2so.yml) publishes `ef2so-<commit>` from `master` and builds `ghcr.io/mbuechner/ef2so/ef2so:candidate-<commit>` from that Git release. The daily run at 08:17 Berlin time reuses the candidate. Syft must find Maven and RPM packages. Trivy blocks every CRITICAL and fixable HIGH finding. After the HTTP probe, Cosign signs and verifies the image and CycloneDX attestation before `:verified` moves. Check the job summary and incident issue for holds, even on a green run.

```sh
gh workflow run ef2so.yml --ref master                     # reconcile the maintained release
gh workflow run ef2so.yml --ref master -f digest="$digest" # historical scan only
gh run download "$run" -p 'evidence-ef2so-*'
```

Registry-only delivery is the default. Keep `DIGESTWERK_REGISTRY_ONLY` enabled until a test namespace and its scoped `EF2SO_OPENSHIFT_KUBECONFIG` are approved. [OpenShift setup](https://github.com/mbuechner/digestwerk/blob/56b281c21174a277294ab227e365f2c596605792/openshift/README.md) uses service `ef2so`, port 8080 and path `/ready`.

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
