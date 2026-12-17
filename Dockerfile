FROM docker.io/library/maven:3-amazoncorretto-25@sha256:268b61031df9f2df64eca05a16bba56daae015ee976f3c5baa469db7d682536c AS build

WORKDIR /build
COPY pom.xml .
COPY src src
ARG SOURCE_DATE_EPOCH=315532802
# Tomcat substitutes URLPATTERN when it starts.
RUN sed -i "s#<url-pattern>/[*]</url-pattern>#<url-pattern>\${URLPATTERN}</url-pattern>#" src/main/webapp/WEB-INF/web.xml \
 && grep -Fq "<url-pattern>\${URLPATTERN}</url-pattern>" src/main/webapp/WEB-INF/web.xml \
 && mvn -B -ntp "-Dproject.build.outputTimestamp=${SOURCE_DATE_EPOCH}" clean verify

FROM docker.io/library/tomcat:11-jre25-temurin-noble@sha256:df9e08b459b7cb8bc9a98820f5a61cb8e88686c0af20f12716fe3f8dc2b72512 AS tomcat-dist

FROM docker.io/library/amazoncorretto:27@sha256:658f58c36a91b8f81a6867356048b360c59cbd8242d6a0e8f0ed2974d4db0ee2
LABEL maintainer="Michael Büchner <m.buechner@dnb.de>"

# The pinned Corretto base predates the Amazon Linux expat security update.
RUN dnf --releasever=2023.12.20261215 -y upgrade expat && dnf clean all

ENV CATALINA_HOME=/opt/tomcat
WORKDIR /opt/tomcat

COPY --from=tomcat-dist /usr/local/tomcat/bin/ /opt/tomcat/bin/
COPY --from=tomcat-dist /usr/local/tomcat/conf/ /opt/tomcat/conf/
COPY --from=tomcat-dist /usr/local/tomcat/lib/ /opt/tomcat/lib/
COPY --from=tomcat-dist /usr/local/tomcat/LICENSE /usr/local/tomcat/NOTICE /usr/local/tomcat/RELEASE-NOTES /opt/tomcat/
COPY docker/logging.properties /opt/tomcat/conf/logging.properties
# Jersey needs an exploded webapp. Tomcat cannot unpack a WAR on a read-only root.
COPY --from=build /build/target/ef2so/ /opt/tomcat/webapps/ROOT/
COPY --from=build /build/target/ef2so-sbom.json /opt/ef2so/ef2so-sbom.json
COPY setenv.sh /opt/tomcat/bin/setenv.sh

# Use the JVM's TLS implementation and the WAR's access log.
RUN sed -i \
      -e '/<Listener className="org\.apache\.catalina\.core\.AprLifecycleListener"/d' \
      -e 's#<Listener className="org\.apache\.catalina\.startup\.VersionLoggerListener"[[:space:]]*/>#<Listener className="org.apache.catalina.startup.VersionLoggerListener" logArgs="false" />#' \
      -e '/<Valve className="org\.apache\.catalina\.valves\.AccessLogValve"/{' \
      -e ':accessLog' -e '/\/>[[:space:]]*$/d' -e 'N; b accessLog' -e '}' conf/server.xml \
 && grep -Fq 'VersionLoggerListener" logArgs="false"' conf/server.xml \
 && ! grep -Eq 'org\.apache\.catalina\.(core\.AprLifecycleListener|valves\.AccessLogValve)"' conf/server.xml

# OpenShift can substitute an arbitrary UID in group 0.
RUN mkdir -p conf/Catalina/localhost logs temp webapps work \
 && chmod g=u logs temp work
VOLUME ["/opt/tomcat/logs", "/opt/tomcat/temp", "/opt/tomcat/work"]

USER 1001:0
EXPOSE 8080
CMD ["/opt/tomcat/bin/catalina.sh", "run"]
