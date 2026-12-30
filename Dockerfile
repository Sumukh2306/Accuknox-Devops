FROM debian:trixie-slim

# netcat-openbsd: wisecow.sh needs `nc -lN`
# fortunes-min: the quote database, skipped otherwise by --no-install-recommends
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      cowsay fortune-mod fortunes-min netcat-openbsd tini \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --system --uid 10001 --no-create-home wisecow

# Debian installs cowsay and fortune in /usr/games
ENV PATH="/usr/games:${PATH}"

COPY --chmod=0755 wisecow.sh /usr/local/bin/wisecow.sh

# The script creates a FIFO in its working directory, so it must be writable
RUN install -d -o wisecow -g wisecow /app
WORKDIR /app
USER 10001

EXPOSE 4499
ENTRYPOINT ["/usr/bin/tini", "-g", "--"]
CMD ["/usr/local/bin/wisecow.sh"]
