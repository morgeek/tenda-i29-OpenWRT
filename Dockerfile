FROM debian:bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    squashfs-tools \
    openssl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /work
COPY . /work

# Example build commands (supply your own official Tenda i29 V1.0 .bin in /data):
#   docker build -t i29-builder .
#   docker run --rm -v "$PWD/../:/data" -e TELNET_PW=ChangeMeStrongPass12 i29-builder \
#     python3 -I build_final.py /data/ORIG.bin /data/telnet_b256.bin
#   docker run --rm -v "$PWD/../:/data" -e ROOT_PW=ChangeMeStrongPass12 i29-builder \
#     python3 tools/build_pro_firmware.py --build /data/ORIG.bin /data/i29_pro.bin --i29prod-bin /data/i29prod
#   (Supply a separately built MIPS32-BE i29prod binary at /data/i29prod.)
