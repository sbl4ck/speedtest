FROM python:3.13-alpine

# Official Ookla Speedtest CLI, for Intel/AMD (x86_64) and ARM (aarch64) NAS models
ARG SPEEDTEST_VERSION=1.2.0
RUN url="https://install.speedtest.net/app/cli/ookla-speedtest-${SPEEDTEST_VERSION}-linux-$(uname -m).tgz" \
 && python -c "import sys, urllib.request as r; r.urlretrieve(sys.argv[1], '/tmp/speedtest.tgz')" "$url" \
 && tar -xzf /tmp/speedtest.tgz -C /usr/local/bin speedtest \
 && rm /tmp/speedtest.tgz

WORKDIR /app
COPY app.py index.html ./
# NAS shares often save files as owner-only; let the non-root user below read them
RUN chmod 644 app.py index.html

# The CLI stores its licence acceptance in $HOME
ENV HOME=/tmp
USER nobody
EXPOSE 8080
CMD ["python", "app.py"]
