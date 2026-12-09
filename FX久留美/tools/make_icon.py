# -*- coding: utf-8 -*-
"""从 assets/kurumi_face.png 生成多尺寸 Windows 图标 assets/kurumi.ico。

只在需要重新生成图标时跑一次：
    python tools/make_icon.py

依赖 Pillow（打包图标时用，程序运行时不需要）。
"""

import os

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(os.path.dirname(HERE), "assets")
SOURCE = os.path.join(ASSETS, "kurumi_face.png")
TARGET = os.path.join(ASSETS, "kurumi.ico")

SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def main():
    face = Image.open(SOURCE).convert("RGBA")
    side = max(face.size)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(face, ((side - face.size[0]) // 2, (side - face.size[1]) // 2), face)

    # PIL 不会上采样：先放大到 256，否则最小的 256 帧会被静默丢掉
    base = square.resize((256, 256), Image.LANCZOS)
    base.save(TARGET, format="ICO", sizes=SIZES)

    made = sorted(Image.open(TARGET).ico.sizes())
    print(f"生成 {TARGET}")
    print(f"包含尺寸: {made}")


if __name__ == "__main__":
    main()
