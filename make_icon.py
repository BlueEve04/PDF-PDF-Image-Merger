"""生成 exe 图标 icon.ico（PDF 风格：红色圆角底 + 白色 PDF 文字）"""
from PIL import Image, ImageDraw, ImageFont
import os

SIZE = 256
img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
draw = ImageDraw.Draw(img)

# 红色圆角矩形背景
draw.rounded_rectangle([8, 8, SIZE - 8, SIZE - 8], radius=40, fill=(220, 53, 69, 255))

# 查找可用字体
font_paths = [
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arial.ttf",
]
font_path = next((p for p in font_paths if os.path.exists(p)), None)
if font_path:
    font = ImageFont.truetype(font_path, 110)
else:
    font = ImageFont.load_default()

# 白色 "PDF" 文字（水平垂直居中）
draw.text((SIZE / 2, SIZE / 2), "PDF", font=font, fill=(255, 255, 255, 255), anchor="mm")

# 保存为多尺寸 ico
img.save("icon.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("icon.ico 已生成")
