"""
PyInstaller 打包脚本
将 PDF 合并工具打包为单个 exe 文件

使用方法:
    python build_exe.py
    或
    ./venv/Scripts/python.exe build_exe.py
"""

import subprocess
import sys
import os
import shutil


def build_exe():
    """使用 PyInstaller 打包为 exe"""
    project_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(project_dir)

    # 使用 venv 中的 Python（确保依赖完整）
    venv_python = os.path.join(project_dir, "venv", "Scripts", "python.exe")
    if not os.path.exists(venv_python):
        print("[警告] 虚拟环境未找到，使用系统 Python")
        venv_python = sys.executable

    # 清理旧构建
    for d in ["dist", "build"]:
        path = os.path.join(project_dir, d)
        if os.path.exists(path):
            shutil.rmtree(path)
            print(f"已清理: {d}/")

    # 检测 tkinterdnd2
    has_dnd = False
    try:
        import tkinterdnd2
        has_dnd = True
        print("[OK] 检测到 tkinterdnd2（拖拽支持）")
    except ImportError:
        print("[警告] 未安装 tkinterdnd2（拖拽功能不可用）")

    # ── PyInstaller 命令 ──
    cmd = [
        venv_python, "-m", "PyInstaller",
        "--onefile",
        "--windowed",
        "--name", "PDF合并工具",
        "--icon", os.path.join(project_dir, "icon.ico"),
        "--clean",
        "--noconfirm",
        # 隐藏导入（确保所有依赖都被包含）
        "--hidden-import", "fitz",
        "--hidden-import", "PIL",
        "--hidden-import", "PIL.Image",
        "--hidden-import", "PIL._imaging",
        "--hidden-import", "tkinter",
        "--hidden-import", "tkinter.ttk",
        "--hidden-import", "tkinter.filedialog",
        "--hidden-import", "tkinter.messagebox",
        "--hidden-import", "re",
        "--hidden-import", "threading",
        "--hidden-import", "io",
        # 输出路径
        "--distpath", os.path.join(project_dir, "dist"),
        "--workpath", os.path.join(project_dir, "build"),
        "--specpath", os.path.join(project_dir, "build"),
    ]

    if has_dnd:
        cmd.extend([
            "--hidden-import", "tkinterdnd2",
            "--hidden-import", "tkinterdnd2.TkinterDnD",
        ])

    # 入口文件
    cmd.append("pdf_merger_gui.py")

    print("=" * 60)
    print("开始打包 PDF 合并工具...")
    print(f"   Python: {venv_python}")
    print(f"   输出目录: {os.path.join(project_dir, 'dist')}")
    print("=" * 60)
    print()

    # 运行 PyInstaller
    result = subprocess.run(cmd)

    print()
    if result.returncode == 0:
        exe_path = os.path.join(project_dir, "dist", "PDF合并工具.exe")
        if os.path.exists(exe_path):
            size_mb = os.path.getsize(exe_path) / (1024 * 1024)
            print("=" * 60)
            print("打包成功！")
            print(f"输出文件: {exe_path}")
            print(f"文件大小: {size_mb:.1f} MB")
            print("=" * 60)
        else:
            print("[错误] 打包完成但未找到输出文件")
            sys.exit(1)
    else:
        print(f"[错误] 打包失败，返回码: {result.returncode}")
        sys.exit(1)


if __name__ == "__main__":
    build_exe()
