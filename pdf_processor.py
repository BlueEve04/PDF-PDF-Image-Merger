"""
PDF 处理核心模块
- PDF: 无损复制页面（不重新栅格化，输出大小接近输入）
- 图片: 作为单页嵌入（JPEG 压缩）
- 多个文件直接合并为单个 PDF
"""

import fitz  # PyMuPDF
from PIL import Image
import io
import os
from pathlib import Path
from typing import List, Tuple, Union

# 支持的图片格式
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".gif", ".webp"}
PDF_EXTENSION = ".pdf"


class PDFProcessor:
    """PDF/图片处理类：文件 → 图片 → 合并 PDF"""

    @staticmethod
    def pdf_to_images(pdf_path: str, dpi: int = 200) -> List[Image.Image]:
        """
        将 PDF 的每一页转为 PIL Image 列表
        
        Args:
            pdf_path: PDF 文件路径
            dpi: 输出图片的 DPI（默认 200）
        
        Returns:
            PIL Image 对象列表
        """
        images = []
        doc = fitz.open(pdf_path)

        for page_num in range(len(doc)):
            page = doc[page_num]
            # 计算缩放矩阵以达到目标 DPI
            zoom = dpi / 72.0  # PDF 默认 72 DPI
            mat = fitz.Matrix(zoom, zoom)
            pix = page.get_pixmap(matrix=mat)

            # 将 pixmap 转为 PIL Image
            if pix.n < 5:  # RGB 或 RGBA
                mode = "RGBA" if pix.alpha else "RGB"
                img = Image.frombytes(mode, [pix.width, pix.height], pix.samples)
            else:  # CMYK 等
                pix_cmyk = fitz.Pixmap(fitz.csRGB, pix)
                img = Image.frombytes("RGB", [pix_cmyk.width, pix_cmyk.height], pix_cmyk.samples)

            # 统一转为 RGB
            if img.mode != "RGB":
                img = img.convert("RGB")

            images.append(img)

        doc.close()
        return images

    @staticmethod
    def images_to_pdf(images: List[Image.Image], output_path: str) -> None:
        """
        将图片列表合并为一个 PDF 文件
        
        Args:
            images: PIL Image 对象列表
            output_path: 输出 PDF 路径
        """
        if not images:
            raise ValueError("图片列表为空")

        # 使用 PyMuPDF 创建 PDF
        doc = fitz.open()  # 新建空白 PDF

        for img in images:
            # 将 PIL Image 转为字节流
            img_bytes = io.BytesIO()
            img.save(img_bytes, format="PNG")
            img_bytes.seek(0)

            # 创建新页面，尺寸与图片一致
            page = doc.new_page(width=img.width, height=img.height)
            page.insert_image(
                page.rect,
                stream=img_bytes.getvalue(),
            )

        doc.save(output_path)
        doc.close()

    @staticmethod
    def load_image(filepath: str) -> Image.Image:
        """
        加载图片文件为 PIL Image（统一转为 RGB）
        
        Args:
            filepath: 图片文件路径
        
        Returns:
            PIL Image 对象（RGB 模式）
        """
        img = Image.open(filepath)
        if img.mode != "RGB":
            img = img.convert("RGB")
        return img

    @staticmethod
    def is_image_file(filepath: str) -> bool:
        """判断是否为支持的图片文件"""
        return os.path.splitext(filepath)[1].lower() in IMAGE_EXTENSIONS

    @staticmethod
    def is_pdf_file(filepath: str) -> bool:
        """判断是否为 PDF 文件"""
        return filepath.lower().endswith(PDF_EXTENSION)

    @staticmethod
    def merge_files_to_images(
        filepaths: List[str],
        progress_callback=None,
        dpi: int = 200,
    ) -> List[Image.Image]:
        """
        将多个文件（PDF 或图片）依次转为图片列表（拼接所有页）
        - PDF: 每页转为一张图片
        - 图片: 直接作为单页
        
        Args:
            filepaths: 文件路径列表（已排序）
            progress_callback: 进度回调函数 callback(current, total)
            dpi: PDF 转图片时的 DPI
        
        Returns:
            所有页面的 PIL Image 列表
        """
        all_images = []
        total = len(filepaths)

        for idx, fp in enumerate(filepaths):
            if PDFProcessor.is_pdf_file(fp):
                images = PDFProcessor.pdf_to_images(fp, dpi=dpi)
                all_images.extend(images)
            elif PDFProcessor.is_image_file(fp):
                img = PDFProcessor.load_image(fp)
                all_images.append(img)
            else:
                # 尝试作为 PDF 打开
                images = PDFProcessor.pdf_to_images(fp, dpi=dpi)
                all_images.extend(images)

            if progress_callback:
                progress_callback(idx + 1, total)

        return all_images

    @staticmethod
    def merge_files_direct(
        filepaths: List[str],
        output_path: str,
        progress_callback=None,
        image_quality: int = 90,
    ) -> int:
        """
        直接合并文件为单个 PDF（不重新栅格化，输出大小接近输入总和）

        - PDF: 先 bake() 拍扁——把注释/表单字段(含数字签名的证明章外观)
          烘焙成普通页面内容（保留章，丢弃签名校验），再无损复制页面。
          文本保持文本、图片保持图片，因此不会因分辨率导致体积膨胀。
        - 图片: 作为单页嵌入，使用 JPEG 压缩（quality 可调）。

        Args:
            filepaths: 文件路径列表（已排序）
            output_path: 输出 PDF 路径
            progress_callback: 进度回调 callback(current, total)
            image_quality: 图片页的 JPEG 质量（1-100，默认 90）

        Returns:
            合并后的总页数
        """
        if not filepaths:
            raise ValueError("文件列表为空")

        out_doc = fitz.open()
        total = len(filepaths)
        total_pages = 0

        try:
            for idx, fp in enumerate(filepaths):
                if PDFProcessor.is_image_file(fp):
                    PDFProcessor._insert_image_page(
                        out_doc, fp, quality=image_quality)
                    total_pages += 1
                else:
                    # PDF 或其他可由 fitz 打开的文档
                    src = fitz.open(fp)
                    try:
                        if src.is_pdf:
                            # 拍扁：把注释/表单(含数字签名的证明章外观)
                            # 烘焙进页面内容，数字签名本身被丢弃
                            try:
                                src.bake(annots=True, widgets=True)
                            except Exception:
                                # 旧版本或异常时回退为直接复制
                                pass
                        out_doc.insert_pdf(src)
                        total_pages += len(src)
                    finally:
                        src.close()

                if progress_callback:
                    progress_callback(idx + 1, total)

            # garbage=4: 清理未引用对象；deflate=True: 压缩所有流
            out_doc.save(output_path, garbage=4, deflate=True)
            return total_pages
        finally:
            out_doc.close()

    @staticmethod
    def _insert_image_page(doc, filepath: str, quality: int = 90) -> None:
        """
        将图片作为一页插入 PDF（JPEG 压缩，避免 PNG 无损导致的体积膨胀）
        """
        img = Image.open(filepath)
        try:
            # 透明图片合成到白色背景，避免透明区域变成黑色
            if img.mode in ("RGBA", "LA", "P") and (
                    "transparency" in img.info or img.mode == "RGBA"):
                rgba = img.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.split()[-1])
                img = background
            elif img.mode != "RGB":
                img = img.convert("RGB")
            w, h = img.size

            page = doc.new_page(width=w, height=h)

            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=quality, optimize=True)
            buf.seek(0)
            page.insert_image(page.rect, stream=buf.getvalue())
        finally:
            img.close()

    @staticmethod
    def get_file_info(filepath: str) -> dict:
        """获取文件的基本信息（PDF 或图片）"""
        filename = os.path.basename(filepath)

        if PDFProcessor.is_pdf_file(filepath):
            doc = fitz.open(filepath)
            pages = len(doc)
            doc.close()
            file_type = "PDF"
        elif PDFProcessor.is_image_file(filepath):
            try:
                img = Image.open(filepath)
                pages = 1
                file_type = f"图片 ({img.size[0]}×{img.size[1]})"
                img.close()
            except Exception:
                pages = 1
                file_type = "图片"
        else:
            pages = 0
            file_type = "未知"

        return {
            "pages": pages,
            "filename": filename,
            "filepath": filepath,
            "type": file_type,
        }

    @staticmethod
    def estimate_output_size(filepaths: list) -> dict:
        """
        预估合并后 PDF 的大小和总页数

        合并方式为无损复制 PDF 页面、JPEG 压缩图片页面，
        因此输出大小约等于各输入文件大小之和（图片页可能更小）。

        Args:
            filepaths: 文件路径列表

        Returns:
            {"total_pages": int, "estimated_mb": float, "estimated_bytes": int}
        """
        total_pages = 0
        total_bytes = 0

        for fp in filepaths:
            try:
                if PDFProcessor.is_pdf_file(fp):
                    doc = fitz.open(fp)
                    total_pages += len(doc)
                    doc.close()
                elif PDFProcessor.is_image_file(fp):
                    total_pages += 1
                else:
                    # 其他可被 fitz 打开的文档
                    doc = fitz.open(fp)
                    total_pages += len(doc)
                    doc.close()
                total_bytes += os.path.getsize(fp)
            except Exception:
                pass

        # 每页约 2KB 容器开销
        total_bytes += total_pages * 2048

        return {
            "total_pages": total_pages,
            "estimated_mb": round(total_bytes / (1024 * 1024), 2),
            "estimated_bytes": int(total_bytes),
        }

    # 向后兼容的别名
    @staticmethod
    def get_pdf_page_count(pdf_path: str) -> int:
        """获取 PDF 的页数（向后兼容）"""
        return PDFProcessor.get_file_info(pdf_path)["pages"]

    @staticmethod
    def get_pdf_info(filepath: str) -> dict:
        """获取文件的基本信息（向后兼容）"""
        return PDFProcessor.get_file_info(filepath)
