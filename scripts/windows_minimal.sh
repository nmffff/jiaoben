#!/usr/bin/env bash
# Windows x64 MinGW 构建，输出仅用于独立审计。
set -euo pipefail
export PATH="/mingw64/bin:/usr/bin:$PATH"
test "$(gcc -dumpmachine)" = x86_64-w64-mingw32
GITHUB_WORKSPACE="$(cygpath -u "$GITHUB_WORKSPACE")"
target="$(mktemp -d)"
cd "$target"
curl -fsSL --retry 3 https://codeload.github.com/FFmpeg/FFmpeg/tar.gz/refs/tags/n8.0.1 -o src.tar.gz
echo '679aa13a19415d5ddab91e580084e3ab20c963c8240001e5cbb955a97bdd81b1  src.tar.gz' | sha256sum -c -
tar -xzf src.tar.gz
cd FFmpeg-n8.0.1
./configure --prefix="$target/sdk" --disable-autodetect --disable-gpl --disable-nonfree --disable-version3 \
    --disable-network --disable-programs --disable-doc --disable-x86asm \
    --disable-static --enable-shared --disable-debug --disable-everything \
    --enable-avdevice --enable-avfilter --enable-swscale --enable-swresample \
    --enable-decoder=mjpeg,mpeg4,h264,hevc,vp9 --enable-encoder=mjpeg \
    --enable-parser=mjpeg,mpeg4video,h264,hevc,vp9 --enable-demuxer=avi,mov,matroska \
    --enable-muxer=avi,mp4,matroska --enable-protocol=file --extra-cflags=-O1
make -j4
make install
mkdir "$GITHUB_WORKSPACE/mini"
cp -r "$target/sdk" "$GITHUB_WORKSPACE/sdk"
cp COPYING.LGPLv2.1 "$GITHUB_WORKSPACE/sdk/"
cp libav{codec,format,util,device,filter}/*.dll libsw{scale,resample}/*.dll "$GITHUB_WORKSPACE/mini/"
# 只从当前工具链复制实际依赖的运行库，并记录全部 PE 导入。
cd "$GITHUB_WORKSPACE/mini"
for pass in 1 2 3; do
    for dll in *.dll; do
        objdump -p "$dll" | awk '/DLL Name:/ {print $3}' > "$dll.imports"
        while read -r dep; do
            case "$dep" in
                libwinpthread-1.dll|libgcc_s_seh-1.dll|libstdc++-6.dll)
                    test -f "$dep" || cp "/mingw64/bin/$dep" . ;;
            esac
        done < "$dll.imports"
    done
done
cat *.imports
