# Minimal local image for OpenArch Studio demos.
# The official Dockerfile uses a gated dhi.io base and bundles license artifacts
# produced only by the release build; this runs the plain Spring Boot fat jar on a
# public JRE, which is all that's needed to run the server locally.
FROM eclipse-temurin:25-jre
WORKDIR /app
COPY target/openarch-app-*.jar /app/app.jar
EXPOSE 8080
ENTRYPOINT ["java", "-jar", "/app/app.jar"]
