#!/usr/bin/env bash
# 仅用于 Linux 内部复现。传入已核验的两个源码压缩包和新的临时目录。
set -euo pipefail
ffmpeg="$(realpath "$1")"
pyav="$(realpath "$2")"
target="$(realpath -m "$3")"
printf '%s  %s\n' 679aa13a19415d5ddab91e580084e3ab20c963c8240001e5cbb955a97bdd81b1 "$ffmpeg" a094b4fd87a3721dacf02794d3d2c82b8d712c85b9534437e82a8a978c175ffd "$pyav" | sha256sum -c -
mkdir "$target"
mkdir "$target/ffmpeg" "$target/pyav"
tar -xzf "$ffmpeg" --strip-components=1 -C "$target/ffmpeg"
tar -xzf "$pyav" --strip-components=1 -C "$target/pyav"
(
    cd "$target/ffmpeg"
    ./configure --prefix="$target/runtime" --disable-gpl --disable-nonfree --disable-version3 \
        --disable-autodetect --disable-network --disable-x86asm --disable-static --enable-shared \
        --disable-doc --disable-programs --disable-everything \
        --enable-decoder=mjpeg,mpeg4,h264,hevc,vp9 --enable-encoder=mjpeg,mpeg4 \
        --enable-parser=mjpeg,mpeg4video,h264,hevc,vp9 --enable-demuxer=avi,mov,matroska \
        --enable-muxer=avi,mp4,matroska --enable-protocol=file
    make -j2
    make install
)
(
    cd "$target/pyav"
    CC=gcc LDSHARED="gcc -shared" CFLAGS="-O0 -g0" python setup.py --ffmpeg-dir="$target/runtime" build_ext --inplace -j2
)
export LD_LIBRARY_PATH="$target/runtime/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export PYTHONPATH="$target/pyav${PYTHONPATH:+:$PYTHONPATH}"
python -m scripts.codec_check
python -m pytest -q
