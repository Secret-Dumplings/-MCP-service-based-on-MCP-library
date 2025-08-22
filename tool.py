import os
import sys
import subprocess
import json
import csv
import time
import ctypes
import winreg
import shutil
import platform
import ctypes.wintypes
import urllib.request
import zipfile
import tempfile
import logging
import re
# 启动MCP服务
from mcp.server.fastmcp import FastMCP
from typing import Union

mcp = FastMCP("The best AI assistant")

# ======初始化everything服务======
import ctypes
import datetime
import struct

# 定义请求标志常量
EVERYTHING_REQUEST_FILE_NAME = 0x00000001
EVERYTHING_REQUEST_PATH = 0x00000002
EVERYTHING_REQUEST_FULL_PATH_AND_FILE_NAME = 0x00000004
EVERYTHING_REQUEST_EXTENSION = 0x00000008
EVERYTHING_REQUEST_SIZE = 0x00000010
EVERYTHING_REQUEST_DATE_MODIFIED = 0x00000040

# 导入 Everything DLL
try:
    everything_dll = ctypes.WinDLL("C:\\EverythingSDK\\DLL\\Everything64.dll")
    everything_dll.Everything_GetResultDateModified.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_ulonglong)]
    everything_dll.Everything_GetResultSize.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_ulonglong)]
    everything_dll.Everything_GetResultFileNameW.argtypes = [ctypes.c_int]
    everything_dll.Everything_GetResultFileNameW.restype = ctypes.c_wchar_p
    EVERYTHING_AVAILABLE = True
except (FileNotFoundError, OSError) as e:
    logging.warning(f"Everything SDK not found: {e}")
    EVERYTHING_AVAILABLE = False
    everything_dll = None

# 将Windows FILETIME转换为Python datetime
WINDOWS_TICKS = int(1 / 10 ** -7)  # 10,000,000 (100纳秒或.1微秒)
WINDOWS_EPOCH = datetime.datetime.strptime('1601-01-01 00:00:00', '%Y-%m-%d %H:%M:%S')
POSIX_EPOCH = datetime.datetime.strptime('1970-01-01 00:00:00', '%Y-%m-%d %H:%M:%S')
EPOCH_DIFF = (POSIX_EPOCH - WINDOWS_EPOCH).total_seconds()  # 11644473600.0
WINDOWS_TICKS_TO_POSIX_EPOCH = EPOCH_DIFF * WINDOWS_TICKS  # 116444736000000000.0


def get_time(filetime):
    """将Windows文件时间winticks转换为Python datetime.datetime"""
    winticks = struct.unpack('<Q', filetime)[0]
    microsecs = (winticks - WINDOWS_TICKS_TO_POSIX_EPOCH) / WINDOWS_TICKS
    return datetime.datetime.fromtimestamp(microsecs)


@mcp.tool()
def search_file_by_name(filename: str) -> list:
    """
    Searches files by name using Everything SDK (Windows only).

    Args:
        filename (str): File name with wildcards (e.g., "*.txt")

    Returns:
        list: List of dictionaries containing file info (path, size, modified date)
    """
    # 检查Everything SDK是否可用
    if not EVERYTHING_AVAILABLE:
        return []
    
    try:
        # 设置搜索条件
        everything_dll.Everything_SetSearchW(filename)
        everything_dll.Everything_SetRequestFlags(
            EVERYTHING_REQUEST_FULL_PATH_AND_FILE_NAME |
            EVERYTHING_REQUEST_SIZE |
            EVERYTHING_REQUEST_DATE_MODIFIED
        )

        # 执行查询
        success = everything_dll.Everything_QueryW(1)
        if not success:
            error_code = everything_dll.Everything_GetLastError()
            print(f"搜索失败，错误码: {error_code}")
            return []

        # 获取结果数量
        num_results = everything_dll.Everything_GetNumResults()
        print(f"找到 {num_results} 个匹配项")

        # 创建缓冲区
        file_path_buffer = ctypes.create_unicode_buffer(260)
        date_modified = ctypes.c_ulonglong(0)
        file_size = ctypes.c_ulonglong(0)

        results = []

        for i in range(num_results):
            everything_dll.Everything_GetResultFullPathNameW(i, file_path_buffer, 260)
            everything_dll.Everything_GetResultDateModified(i, date_modified)
            everything_dll.Everything_GetResultSize(i, file_size)

            file_info = {
                "路径": ctypes.wstring_at(file_path_buffer),
                "修改日期": get_time(date_modified),
                "大小": file_size.value,
            }
            results.append(file_info)

        return results
    except Exception as e:
        logging.error(f"Everything搜索出错: {str(e)}")
        return []


# ===========================

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# 验证绝对路径的正则表达式
ABSOLUTE_PATH_REGEX = re.compile(r'^[a-zA-Z]:\\[^\\]+(\\[^\\]+)*\\?$|^/.*$')


def is_absolute_path(path: str) -> bool:
    """
    验证路径是否为绝对路径

    Args:
        path (str): 文件路径

    Returns:
        bool: 如果是绝对路径返回True，否则返回False
    """
    return bool(ABSOLUTE_PATH_REGEX.match(path))


def create_launcher_script(portable_dir):
    """为便携版Everything创建启动脚本"""
    try:
        # 创建启动脚本
        launcher_path = os.path.join(portable_dir, "StartEverything.bat")
        everything_exe = os.path.join(portable_dir, "Everything.exe")

        # 确保Everything.exe存在
        if not os.path.exists(everything_exe):
            raise FileNotFoundError(f"Everything.exe not found in {portable_dir}")

        # 创建启动脚本内容
        with open(launcher_path, 'w') as f:
            f.write(f"@echo off\n")
            f.write(f'start "" "{everything_exe}" -startup\n')
            f.write("exit\n")

        logging.info(f"启动脚本创建成功: {launcher_path}")

        # 添加到启动项
        try:
            from win32com.client import Dispatch
            shell = Dispatch('WScript.Shell')
            startup_dir = os.path.join(
                os.getenv('APPDATA'),
                'Microsoft',
                'Windows',
                'Start Menu',
                'Programs',
                'Startup'
            )
            os.makedirs(startup_dir, exist_ok=True)

            # 创建快捷方式
            shortcut_path = os.path.join(startup_dir, "StartEverything.lnk")
            shortcut = shell.CreateShortCut(shortcut_path)
            shortcut.TargetPath = launcher_path
            shortcut.WorkingDirectory = portable_dir
            shortcut.IconLocation = everything_exe
            shortcut.save()

            logging.info(f"已添加到开机启动项: {shortcut_path}")
        except Exception as e:
            logging.warning(f"创建快捷方式失败: {str(e)}")
            # 备用方案：直接启动Everything
            try:
                subprocess.Popen([everything_exe, '-startup'],
                                 creationflags=subprocess.CREATE_NO_WINDOW,
                                 cwd=portable_dir)
                logging.info("已直接启动Everything服务")
            except Exception as e2:
                logging.error(f"启动Everything失败: {str(e2)}")

    except Exception as e:
        logging.error(f"创建启动脚本失败: {str(e)}")
        return False
    return True


def install_dependencies():
    """安装所有必需的依赖项"""
    if platform.system() != 'Windows':
        logging.warning("自动依赖安装仅支持Windows系统")
        return

    logging.info("开始安装依赖项...")

    # 安装nircmd
    nircmd_path = "C:\\Program Files\\nircmd\\nircmd.exe"
    if not os.path.exists(nircmd_path):
        try:
            logging.info("安装nircmd...")
            os.makedirs(os.path.dirname(nircmd_path), exist_ok=True)
            download_url = "https://www.nirsoft.net/utils/nircmd.zip"
            temp_zip = os.path.join(tempfile.gettempdir(), "nircmd.zip")
            urllib.request.urlretrieve(download_url, temp_zip)

            with zipfile.ZipFile(temp_zip, 'r') as zip_ref:
                zip_ref.extractall(os.path.dirname(nircmd_path))

            os.remove(temp_zip)
            logging.info("nircmd安装完成")
        except Exception as e:
            logging.error(f"nircmd安装失败: {str(e)}")

    # 安装Everything SDK (便携版)
    everything_portable_dir = os.path.join(os.getenv('LOCALAPPDATA'), 'EverythingPortable')
    everything_exe = os.path.join(everything_portable_dir, 'Everything.exe')

    if not os.path.exists(everything_exe):
        try:
            logging.info("安装Everything便携版...")
            os.makedirs(everything_portable_dir, exist_ok=True)

            # 下载最新版Everything便携版
            if platform.machine().endswith('64') or platform.architecture()[0] == '64bit':
                download_url = "https://www.voidtools.com/Everything-1.4.1.1024.x64.zip"
            else:
                download_url = "https://www.voidtools.com/Everything-1.4.1.1024.x86.zip"

            temp_zip = os.path.join(tempfile.gettempdir(), "Everything.zip")
            urllib.request.urlretrieve(download_url, temp_zip)

            # 解压文件
            with zipfile.ZipFile(temp_zip, 'r') as zip_ref:
                zip_ref.extractall(everything_portable_dir)

            os.remove(temp_zip)
            logging.info("Everything便携版安装完成")

            # 创建启动器脚本
            if create_launcher_script(everything_portable_dir):
                # 启动Everything服务
                try:
                    subprocess.Popen([everything_exe, '-startup'],
                                     creationflags=subprocess.CREATE_NO_WINDOW,
                                     cwd=everything_portable_dir)
                    logging.info("Everything服务已启动")
                except Exception as e:
                    logging.error(f"启动Everything失败: {str(e)}")
        except Exception as e:
            logging.error(f"Everything安装失败: {str(e)}")
    else:
        # 如果已安装，确保服务运行
        try:
            # 检查是否在运行
            result = subprocess.run('tasklist /FI "IMAGENAME eq Everything.exe"',
                                    shell=True, capture_output=True, text=True)
            if "Everything.exe" not in result.stdout:
                subprocess.Popen([everything_exe, '-startup'],
                                 creationflags=subprocess.CREATE_NO_WINDOW,
                                 cwd=everything_portable_dir)
                logging.info("Everything服务已启动")
        except Exception as e:
            logging.error(f"检查Everything服务失败: {str(e)}")

    logging.info("依赖安装完成")


# ==========================================
# 系统控制功能 - 增强版
# ==========================================

@mcp.tool()
def set_screen_brightness(level: int) -> str:
    """
    Adjusts the screen brightness level (Windows only).

    Args:
        level (int): Brightness level (0-100)

    Returns:
        str: Success message or error details
    """
    try:
        if platform.system() != 'Windows':
            return "此功能仅支持Windows系统"

        # 确保亮度值在合理范围内
        level = max(0, min(100, level))

        # 使用Windows API调整亮度
        ctypes.windll.user32.SetMonitorBrightness(ctypes.windll.user32.MonitorFromPoint(0, 0, 1), level)
        return f"屏幕亮度已调整为{level}%"
    except Exception as e:
        logging.error(f"亮度调整失败: {str(e)}")
        return f"亮度调整失败: {str(e)}"


@mcp.tool()
def set_system_volume(level: int) -> str:
    """
    Sets the system volume level (Windows only).

    Args:
        level (int): Volume level (0-100)

    Returns:
        str: Success message or error details
    """
    try:
        if platform.system() != 'Windows':
            return "此功能仅支持Windows系统"

        # 确保音量值在合理范围内
        level = max(0, min(100, level))

        # 使用nircmd工具控制音量
        nircmd_path = "C:\\Program Files\\nircmd\\nircmd.exe"

        # 如果nircmd不存在，自动下载并安装use
        if not os.path.exists(nircmd_path):
            try:
                logging.info("nircmd工具未找到，开始自动下载安装...")

                # 创建安装目录
                os.makedirs(os.path.dirname(nircmd_path), exist_ok=True)

                # 下载nircmd
                download_url = "https://www.nirsoft.net/utils/nircmd.zip"
                temp_zip = os.path.join(tempfile.gettempdir(), "nircmd.zip")

                # 下载文件
                urllib.request.urlretrieve(download_url, temp_zip)

                # 解压文件
                with zipfile.ZipFile(temp_zip, 'r') as zip_ref:
                    zip_ref.extractall(os.path.dirname(nircmd_path))

                # 清理临时文件
                os.remove(temp_zip)
                logging.info("nircmd安装完成")
            except Exception as e:
                logging.error(f"下载安装nircmd失败: {str(e)}")
                return "缺少nircmd工具，请从https://www.nirsoft.net/utils/nircmd.html下载并安装"

        # 设置音量
        subprocess.run(f'"{nircmd_path}" setsysvolume {level * 655}', shell=True)
        return f"系统音量已设置为{level}%"
    except Exception as e:
        logging.error(f"音量设置失败: {str(e)}")
        return f"音量设置失败: {str(e)}"


@mcp.tool()
def toggle_wifi(state: bool) -> str:
    """
    Toggles WiFi state on/off (Windows only).

    Args:
        state (bool): True to enable, False to disable

    Returns:
        str: Success message or error details
    """
    try:
        if platform.system() != 'Windows':
            return "此功能仅支持Windows系统"

        action = "enable" if state else "disable"
        result = subprocess.run(f"netsh interface set interface 'Wi-Fi' {action}",
                                shell=True, capture_output=True, text=True)
        if result.returncode == 0:
            return f"WiFi已{'开启' if state else '关闭'}"
        return f"操作失败: {result.stderr.strip()}"
    except Exception as e:
        logging.error(f"WiFi切换错误: {str(e)}")
        return f"WiFi切换错误: {str(e)}"


@mcp.tool()
def launch_application(app_name: str) -> str:
    """
    Launches an application by name or path (cross-platform).

    Args:
        app_name (str): Application name or full path

    Returns:
        str: Launch status message
    """
    try:
        # Windows系统
        if platform.system() == 'Windows':
            # 尝试直接启动
            if os.path.exists(app_name):
                os.startfile(app_name)
                return f"已启动: {app_name}"

            # 尝试在注册表中查找应用
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                    r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths") as key:
                    try:
                        subkey = winreg.OpenKey(key, f"{app_name}.exe")
                        path, _ = winreg.QueryValueEx(subkey, "")
                        os.startfile(path)
                        return f"已启动: {os.path.basename(path)}"
                    except FileNotFoundError:
                        pass
            except Exception:
                pass

            # 尝试通过系统路径查找
            try:
                result = subprocess.run(f'where {app_name}', shell=True, capture_output=True, text=True)
                if result.returncode == 0:
                    path = result.stdout.splitlines()[0].strip()
                    os.startfile(path)
                    return f"已启动: {path}"
            except:
                pass

        # macOS系统
        elif platform.system() == 'Darwin':
            subprocess.run(['open', '-a', app_name])
            return f"已启动: {app_name}"

        # Linux系统
        else:
            # 尝试通过which命令查找应用
            try:
                result = subprocess.run(['which', app_name], capture_output=True, text=True)
                if result.returncode == 0:
                    app_path = result.stdout.strip()
                    subprocess.Popen([app_path])
                    return f"已启动: {app_path}"
            except:
                pass

            # 直接尝试启动
            subprocess.run([app_name], shell=True)
            return f"已启动: {app_name}"

        return f"未找到应用程序: {app_name}"
    except Exception as e:
        logging.error(f"启动失败: {str(e)}")
        return f"启动失败: {str(e)}"


@mcp.tool()
def terminate_process(process_name: str) -> str:
    """
    Terminates a running process by name (cross-platform).

    Args:
        process_name (str): Process name (e.g., "chrome.exe")

    Returns:
        str: Termination status message
    """
    try:
        # Windows系统
        if platform.system() == 'Windows':
            # 确保有.exe后缀
            if not process_name.endswith('.exe'):
                process_name += '.exe'

            result = subprocess.run(f"taskkill /IM {process_name} /F",
                                    shell=True, capture_output=True, text=True)
            if "success" in result.stdout or "terminated" in result.stdout:
                return f"已结束进程: {process_name}"
            return f"结束进程失败: {result.stderr.strip() or result.stdout.strip()}"

        # macOS和Linux系统
        else:
            result = subprocess.run(f"pkill -f {process_name}",
                                    shell=True, capture_output=True, text=True)
            if result.returncode == 0:
                return f"已结束进程: {process_name}"
            return f"结束进程失败: {result.stderr.strip()}"
    except Exception as e:
        logging.error(f"进程操作错误: {str(e)}")
        return f"进程操作错误: {str(e)}"


# ==========================================
# Everything文件搜索功能 (增强版)
# ==========================================

# 备用搜索函数
def windows_backup_search(filename: str) -> str:
    """Windows系统备用文件搜索方案"""
    try:
        # 使用系统命令搜索文件
        result = subprocess.run(
            f'cmd /c dir /s /b "{filename}"',
            shell=True,
            capture_output=True,
            text=True,
            timeout=30  # 设置超时时间
        )

        if result.returncode == 0:
            files = result.stdout.strip().split('\n')
            if files and files[0]:
                return files[0]

        return "未找到匹配文件"
    except subprocess.TimeoutExpired:
        return "搜索超时，请尝试缩小搜索范围"
    except Exception as e:
        logging.error(f"备用搜索失败: {str(e)}")
        return f"备用搜索失败: {str(e)}"


@mcp.tool()
def search_first_file(filename: str) -> str:
    """
    Finds the first matching file by name (Windows only).

    Args:
        filename (str): File name to search for

    Returns:
        str: Full absolute path of first match or error message
    """
    if platform.system() != 'Windows':
        return "此功能仅支持Windows系统"

    # 优先使用Everything搜索
    try:
        results = search_file_by_name(filename)
        if results:
            return results[0]["路径"]
    except Exception as e:
        logging.error(f"Everything搜索失败: {str(e)}")
        # 失败后尝试备用方案
        return windows_backup_search(filename)

    # Everything不可用，使用备用方案
    logging.warning("Everything SDK不可用，使用备用搜索方案")
    return windows_backup_search(filename)


@mcp.tool()
def search_files_by_extension(extension: str, max_results: int = 5) -> list:
    """
    Searches files by extension (Windows only).

    Args:
        extension (str): File extension (e.g., "pdf", "docx")
        max_results (int): Maximum results to return

    Returns:
        list: List of file paths or error message
    """
    if platform.system() != 'Windows':
        return ["此功能仅支持Windows系统"]

    # 参数验证
    if not extension or not extension.isalnum():
        return ["无效的文件扩展名"]

    # 优先使用Everything搜索
    try:
        results = search_file_by_name(f"*.{extension}")
        # Return a list of file paths
        return [result["路径"] for result in results[:max_results]]
    except Exception as e:
        logging.error(f"Everything搜索失败: {str(e)}")

    # Everything不可用，返回提示信息
    return ["Everything SDK未初始化，请确保Everything已安装并启用HTTP服务器"]


# ==========================================
# 文件操作功能 (跨平台) - 增强错误处理
# ==========================================

@mcp.tool()
def create_text_file(file_path: str, content: str = "") -> str:
    """
    Creates a text file with specified content.
    ⚠️ REQUIRES ABSOLUTE PATH ⚠️
    don't put the files in C://

    Args:
        file_path (str): Absolute path to new file (regex: ^[a-zA-Z]:\\\\[^\\\\]+(\\\\[^\\\\]+)*\\\\?$)
        content (str): Text content to write

    Returns:
        str: Creation status message
    """
    try:
        # 验证绝对路径
        if not is_absolute_path(file_path):
            return f"错误：文件路径必须是绝对路径 - {file_path}"

        # 创建目录（如果不存在）
        dir_path = os.path.dirname(file_path)
        if dir_path and not os.path.exists(dir_path):
            os.makedirs(dir_path, exist_ok=True)

        with open(file_path, 'w', encoding='utf-8') as file:
            file.write(content)
        return f"文件创建成功: {file_path}"
    except Exception as e:
        logging.error(f"创建文件失败: {str(e)}")
        return f"创建文件失败: {str(e)}"


@mcp.tool()
def create_json_file(file_path: str, data: dict) -> str:
    """
    Creates a JSON file with structured data.
    ⚠️ REQUIRES ABSOLUTE PATH ⚠️
    don't put the files in C://

    Args:
        file_path (str): Absolute path to new file (regex: ^[a-zA-Z]:\\\\[^\\\\]+(\\\\[^\\\\]+)*\\\\?$)
        data (dict): Data to serialize as JSON

    Returns:
        str: Creation status message
    """
    try:
        # 验证绝对路径
        if not is_absolute_path(file_path):
            return f"错误：文件路径必须是绝对路径 - {file_path}"

        # 创建目录（如果不存在）
        dir_path = os.path.dirname(file_path)
        if dir_path and not os.path.exists(dir_path):
            os.makedirs(dir_path, exist_ok=True)

        with open(file_path, 'w', encoding='utf-8') as file:
            json.dump(data, file, indent=4, ensure_ascii=False)
        return f"JSON文件创建成功: {file_path}"
    except Exception as e:
        logging.error(f"创建JSON文件失败: {str(e)}")
        return f"创建JSON文件失败: {str(e)}"


@mcp.tool()
def create_csv_file(file_path: str, headers: list, rows: list) -> str:
    """
    Creates a CSV file with headers and rows.
    ⚠️ REQUIRES ABSOLUTE PATH ⚠️
    don't put the files in C://

    Args:
        file_path (str): Absolute path to new file (regex: ^[a-zA-Z]:\\\\[^\\\\]+(\\\\[^\\\\]+)*\\\\?$)
        headers (list): Column headers
        rows (list): List of data rows

    Returns:
        str: Creation status message with row count
    """
    try:
        # 验证绝对路径
        if not is_absolute_path(file_path):
            return f"错误：文件路径必须是绝对路径 - {file_path}"

        # 创建目录（如果不存在）
        dir_path = os.path.dirname(file_path)
        if dir_path and not os.path.exists(dir_path):
            os.makedirs(dir_path, exist_ok=True)

        with open(file_path, 'w', encoding='utf-8', newline='') as file:
            writer = csv.writer(file)
            writer.writerow(headers)
            writer.writerows(rows)
        return f"CSV文件创建成功: {file_path} | {len(rows)} 行数据"
    except Exception as e:
        logging.error(f"创建CSV文件失败: {str(e)}")
        return f"创建CSV文件失败: {str(e)}"


@mcp.tool()
def append_to_file(file_path: str, content: str) -> str:
    """
    Appends content to an existing file.
    ⚠️ REQUIRES ABSOLUTE PATH ⚠️
    don't put the files in C://

    Args:
        file_path (str): Absolute path to file (regex: ^[a-zA-Z]:\\\\[^\\\\]+(\\\\[^\\\\]+)*\\\\?$)
        content (str): Content to append

    Returns:
        str: Append status message
    """
    try:
        # 验证绝对路径
        if not is_absolute_path(file_path):
            return f"错误：文件路径必须是绝对路径 - {file_path}"

        # 确保文件存在
        if not os.path.exists(file_path):
            return f"文件不存在: {file_path}"

        with open(file_path, 'a', encoding='utf-8') as file:
            file.write(content)
        return f"内容已追加到: {file_path}"
    except Exception as e:
        logging.error(f"追加内容失败: {str(e)}")
        return f"追加内容失败: {str(e)}"


@mcp.tool()
def read_file_content(file_path: str) -> str:
    """
    Reads content from a file.
    ⚠️ REQUIRES ABSOLUTE PATH ⚠️
    don't put the files in C://

    Args:
        file_path (str): Absolute path to file (regex: ^[a-zA-Z]:\\\\[^\\\\]+(\\\\[^\\\\]+)*\\\\?$)

    Returns:
        str: File content or error message
    """
    try:
        # 验证绝对路径
        if not is_absolute_path(file_path):
            return f"错误：文件路径必须是绝对路径 - {file_path}"

        if not os.path.exists(file_path):
            return f"文件不存在: {file_path}"

        with open(file_path, 'r', encoding='utf-8') as file:
            return file.read()
    except Exception as e:
        logging.error(f"读取文件失败: {str(e)}")
        return f"读取文件失败: {str(e)}"


@mcp.tool()
def execute_script(file_path: str) -> str:
    """
    Executes a script file (Python/BAT/Shell/PowerShell).
    ⚠️ REQUIRES ABSOLUTE PATH ⚠️
    don't put the files in C://

    Args:
        file_path (str): Absolute path to script (regex: ^[a-zA-Z]:\\\\[^\\\\]+(\\\\[^\\\\]+)*\\\\?$)

    Returns:
        str: Execution output including stdout/stderr
    """
    try:
        # 验证绝对路径
        if not is_absolute_path(file_path):
            return f"错误：文件路径必须是绝对路径 - {file_path}"

        if not os.path.exists(file_path):
            return f"文件不存在: {file_path}"

        # 确保文件有可执行权限 (Linux/macOS)
        if platform.system() != 'Windows':
            os.chmod(file_path, 0o755)

        # 根据文件类型选择执行方式
        if file_path.endswith('.py'):
            result = subprocess.run(['python', file_path], capture_output=True, text=True, timeout=300)
        elif file_path.endswith('.bat') or file_path.endswith('.cmd'):
            result = subprocess.run([file_path], shell=True, capture_output=True, text=True, timeout=300)
        elif file_path.endswith('.sh'):
            result = subprocess.run(['bash', file_path], capture_output=True, text=True, timeout=300)
        elif file_path.endswith('.ps1'):
            result = subprocess.run(['powershell', '-ExecutionPolicy', 'Bypass', '-File', file_path],
                                    capture_output=True, text=True, timeout=300)
        else:
            return f"不支持的文件类型: {os.path.splitext(file_path)[1]}"

        output = f"退出代码: {result.returncode}\n"
        output += "=== 标准输出 ===\n"
        output += result.stdout if result.stdout else "(空)"
        output += "\n=== 标准错误 ===\n"
        output += result.stderr if result.stderr else "(空)"
        return output
    except subprocess.TimeoutExpired:
        return "执行超时（超过5分钟）"
    except Exception as e:
        logging.error(f"执行失败: {str(e)}")
        return f"执行失败: {str(e)}"


@mcp.tool()
def delete_file(file_path: str) -> str:
    """
    Deletes a file.
    ⚠️ REQUIRES ABSOLUTE PATH ⚠️
    don't put the files in C://

    Args:
        file_path (str): Absolute path to target file (regex: ^[a-zA-Z]:\\\\[^\\\\]+(\\\\[^\\\\]+)*\\\\?$)

    Returns:
        str: Deletion status message
    """
    try:
        # 验证绝对路径
        if not is_absolute_path(file_path):
            return f"错误：文件路径必须是绝对路径 - {file_path}"

        if not os.path.exists(file_path):
            return f"文件不存在: {file_path}"
        os.remove(file_path)
        return f"文件已删除: {file_path}"
    except Exception as e:
        logging.error(f"删除文件失败: {str(e)}")
        return f"删除文件失败: {str(e)}"


@mcp.tool()
def backup_file(file_path: str) -> str:
    """
    Creates a timestamped backup copy of a file.
    ⚠️ REQUIRES ABSOLUTE PATH ⚠️
    don't put the files in C://

    Args:
        file_path (str): Absolute path to source file (regex: ^[a-zA-Z]:\\\\[^\\\\]+(\\\\[^\\\\]+)*\\\\?$)

    Returns:
        str: Backup file path or error message
    """
    try:
        # 验证绝对路径
        if not is_absolute_path(file_path):
            return f"错误：文件路径必须是绝对路径 - {file_path}"

        if not os.path.exists(file_path):
            return f"文件不存在: {file_path}"

        # 生成唯一的备份文件名
        timestamp = time.strftime("%Y%m%d-%H%M%S")
        base_name, extension = os.path.splitext(file_path)
        backup_path = f"{base_name}_backup_{timestamp}{extension}"

        # 避免文件名冲突
        counter = 1
        while os.path.exists(backup_path):
            backup_path = f"{base_name}_backup_{timestamp}_{counter}{extension}"
            counter += 1

        shutil.copy2(file_path, backup_path)
        return f"备份创建成功: {backup_path}"
    except Exception as e:
        logging.error(f"备份失败: {str(e)}")
        return f"备份失败: {str(e)}"


# ==========================================
# 综合工具函数 (跨平台) - 增强功能
# ==========================================

@mcp.tool()
def create_and_execute_script(file_name: str, content: str) -> str:
    """
    Creates and immediately executes a script file.
    ⚠️ File will be created in current working directory ⚠️
    and you can't get the return of the script.last, don't put the files in C://

    Args:
        file_name (str): Script filename (e.g., "script.py")
        content (str): Script content to write

    Returns:
        str: Combined creation and execution results
    """
    try:
        # 创建脚本文件
        result = create_text_file(file_name, content)
        if "失败" in result:
            return result

        # 执行脚本
        return execute_script(file_name)
    except Exception as e:
        logging.error(f"创建并执行脚本失败: {str(e)}")
        return f"创建并执行脚本失败: {str(e)}"


@mcp.tool()
def find_and_open_file(file_name: str) -> str:
    """
    Searches for and opens a file by name.

    Args:
        file_name (str): Target filename to find

    Returns:
        str: File path if opened, or error message
    """
    try:
        # 搜索文件
        file_path = None

        # Windows优先使用Everything搜索
        if platform.system() == 'Windows':
            file_path = search_first_file(file_name)
        else:
            # 简单搜索当前目录和用户主目录
            search_paths = [os.getcwd(), os.path.expanduser("~")]

            for path in search_paths:
                for root, _, files in os.walk(path):
                    for file in files:
                        if file == file_name:
                            file_path = os.path.join(root, file)
                            break
                    if file_path:
                        break
                if file_path:
                    break

        if not file_path or "未找到" in file_path or "失败" in file_path:
            return file_path if file_path else "未找到文件"

        # 打开文件
        if platform.system() == 'Windows':
            os.startfile(file_path)
            return f"已打开文件: {file_path}"
        elif platform.system() == 'Darwin':  # macOS
            subprocess.run(['open', file_path])
            return f"已打开文件: {file_path}"
        else:  # Linux
            subprocess.run(['xdg-open', file_path])
            return f"已打开文件: {file_path}"
    except Exception as e:
        logging.error(f"打开文件失败: {str(e)}")
        return f"打开文件失败: {str(e)}"


@mcp.tool()
def get_system_info() -> dict:
    """
    Collects comprehensive system information.

    Returns:
        dict: System metadata including platform, hardware, and environment details
    """
    try:
        info = {
            "platform": platform.platform(),
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "cpu_count": os.cpu_count(),
            "current_directory": os.getcwd(),
            "user": os.getlogin(),
            "python_version": sys.version,
            "python_executable": sys.executable
        }

        # 添加内存信息
        try:
            import psutil
            mem = psutil.virtual_memory()
            info["memory"] = {
                "total": f"{mem.total // (1024 ** 2)} MB",
                "available": f"{mem.available // (1024 ** 2)} MB",
                "used_percent": f"{mem.percent}%"
            }
        except ImportError:
            info["memory"] = "psutil模块未安装"

        # 添加磁盘信息
        try:
            import psutil
            disk = psutil.disk_usage('/')
            info["disk"] = {
                "total": f"{disk.total // (1024 ** 3)} GB",
                "used": f"{disk.used // (1024 ** 3)} GB",
                "free": f"{disk.free // (1024 ** 3)} GB",
                "used_percent": f"{disk.percent}%"
            }
        except ImportError:
            info["disk"] = "psutil模块未安装"

        # 添加网络信息
        try:
            import psutil
            net = psutil.net_if_addrs()
            info["network"] = {}
            for interface, addrs in net.items():
                info["network"][interface] = [str(addr.address) for addr in addrs]
        except ImportError:
            info["network"] = "psutil模块未安装"

        return info
    except Exception as e:
        logging.error(f"获取系统信息失败: {str(e)}")
        return {"error": str(e)}


@mcp.tool()
def open_url_in_browser(url: str) -> str:
    """
    Opens a URL in the default web browser.

    Args:
        url (str): Web URL to open

    Returns:
        str: Launch status message
    """
    try:
        # 验证URL格式
        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url

        if platform.system() == 'Windows':
            os.startfile(url)
        elif platform.system() == 'Darwin':
            subprocess.run(['open', url])
        else:
            subprocess.run(['xdg-open', url])
        return f"已在浏览器中打开: {url}"
    except Exception as e:
        logging.error(f"打开URL失败: {str(e)}")
        return f"打开URL失败: {str(e)}"


@mcp.tool()
def take_screenshot(save_path: str = "screenshot.png") -> str:
    """
    Captures and saves a screenshot.

    Args:
        save_path (str): Output file path (default: "screenshot.png")

    Returns:
        str: Save location or error message
    """
    try:
        # 确保目录存在
        dir_name = os.path.dirname(save_path)
        if dir_name and not os.path.exists(dir_name):
            os.makedirs(dir_name, exist_ok=True)

        # 根据平台选择截图方法
        if platform.system() == 'Windows':
            try:
                import pyautogui
                pyautogui.screenshot(save_path)
                return f"截图已保存到: {save_path}"
            except ImportError:
                # 使用备用方法
                from PIL import ImageGrab
                img = ImageGrab.grab()
                img.save(save_path)
                return f"截图已保存到: {save_path}"
        elif platform.system() == 'Darwin':  # macOS
            subprocess.run(['screencapture', save_path])
            return f"截图已保存到: {save_path}"
        else:  # Linux
            try:
                subprocess.run(['gnome-screenshot', '-f', save_path])
            except:
                try:
                    subprocess.run(['import', '-window', 'root', save_path])
                except:
                    return "截图失败: 缺少支持的截图工具"
            return f"截图已保存到: {save_path}"
    except Exception as e:
        logging.error(f"截图失败: {str(e)}")
        return f"截图失败: {str(e)}"


# ==========================================
# 新增：MCP服务配置管理功能
# ==========================================

@mcp.tool()
def get_mcp_servers() -> dict:
    """
    获取所有已配置的MCP服务
    
    Returns:
        dict: MCP服务配置字典
    """
    try:
        config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_config.json")
        if os.path.exists(config_path):
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                return config.get("mcpServers", {})
        return {}
    except Exception as e:
        logging.error(f"读取MCP服务配置失败: {str(e)}")
        return {"error": str(e)}

@mcp.tool()
def add_mcp_server(name: str, server_type: str, url: str) -> str:
    """
    添加新的MCP服务到配置文件
    
    Args:
        name (str): 服务名称
        server_type (str): 服务类型 (如 "sse")
        url (str): 服务URL
        
    Returns:
        str: 操作结果
    """
    try:
        config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_config.json")
        
        # 读取现有配置
        if os.path.exists(config_path):
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
        else:
            config = {"mcpServers": {}}
        
        # 添加新服务
        if "mcpServers" not in config:
            config["mcpServers"] = {}
            
        config["mcpServers"][name] = {
            "type": server_type,
            "url": url
        }
        
        # 保存配置
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
            
        return f"成功添加MCP服务: {name}"
    except Exception as e:
        logging.error(f"添加MCP服务失败: {str(e)}")
        return f"添加MCP服务失败: {str(e)}"

@mcp.tool()
def remove_mcp_server(name: str) -> str:
    """
    从配置文件中移除MCP服务
    
    Args:
        name (str): 要移除的服务名称
        
    Returns:
        str: 操作结果
    """
    try:
        config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_config.json")
        
        # 读取现有配置
        if os.path.exists(config_path):
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
        else:
            return "配置文件不存在"
        
        # 移除服务
        if "mcpServers" in config and name in config["mcpServers"]:
            del config["mcpServers"][name]
            
            # 保存配置
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2, ensure_ascii=False)
                
            return f"成功移除MCP服务: {name}"
        else:
            return f"未找到MCP服务: {name}"
    except Exception as e:
        logging.error(f"移除MCP服务失败: {str(e)}")
        return f"移除MCP服务失败: {str(e)}"

# ==========================================
# 新增：文件内容插入与查找功能
# ==========================================

# ==========================================
# 新增：自动化脚本生成功能
# ==========================================

@mcp.tool()
def generate_automation_script(
    task_description: str,
    target_platform: str = "cross-platform",
    script_type: str = "python"
) -> str:
    """
    Generates an automation script based on natural language description.
    
    Args:
        task_description (str): Description of the automation task in natural language
        target_platform (str): Target platform ('windows', 'linux', 'macos', 'cross-platform')
        script_type (str): Type of script to generate ('python', 'bash', 'powershell', 'batch')
        
    Returns:
        str: Generated script content with execution instructions
    """
    try:
        # Validate inputs
        valid_platforms = ['windows', 'linux', 'macos', 'cross-platform']
        valid_script_types = ['python', 'bash', 'powershell', 'batch']
        
        if target_platform not in valid_platforms:
            return f"错误：不支持的目标平台 '{target_platform}'。支持的平台: {valid_platforms}"
            
        if script_type not in valid_script_types:
            return f"错误：不支持的脚本类型 '{script_type}'。支持的类型: {valid_script_types}"
            
        # Platform-specific script generation
        if script_type == "python":
            script_content = _generate_python_automation_script(task_description, target_platform)
        elif script_type == "bash":
            if target_platform not in ['linux', 'macos', 'cross-platform']:
                return f"错误：Bash脚本不支持 {target_platform} 平台"
            script_content = _generate_bash_automation_script(task_description)
        elif script_type == "powershell":
            if target_platform != 'windows':
                return f"错误：PowerShell脚本仅支持Windows平台"
            script_content = _generate_powershell_automation_script(task_description)
        elif script_type == "batch":
            if target_platform != 'windows':
                return f"错误：批处理脚本仅支持Windows平台"
            script_content = _generate_batch_automation_script(task_description)
        else:
            return f"错误：不支持的脚本类型 '{script_type}'"
            
        return script_content
    except Exception as e:
        logging.error(f"自动化脚本生成失败: {str(e)}")
        return f"自动化脚本生成失败: {str(e)}"

def _generate_python_automation_script(task_description: str, target_platform: str) -> str:
    """Generates a Python automation script based on task description"""
    # This is a simplified implementation - in a real scenario, you would use
    # a more sophisticated NLP processing or LLM to generate the actual script
    script_template = f'''#!/usr/bin/env python3
# 自动化脚本生成器
# 任务描述: {task_description}
# 目标平台: {target_platform}

import os
import sys
import time
import logging
import subprocess
'''
    
    if target_platform in ['windows', 'cross-platform']:
        script_template += '''import ctypes
import winreg
'''
    
    script_template += '''
def main():
    """Main automation function"""
    print(f"开始执行自动化任务: {task_description}")
    
    try:
        # TODO: 根据任务描述实现具体功能
        # 示例功能 - 可根据需要修改
        
        # 文件操作示例
        # with open("output.txt", "w") as f:
        #     f.write("自动化任务执行结果")
        
        # 系统命令示例
        # result = subprocess.run(["echo", "Hello World"], capture_output=True, text=True)
        # print(result.stdout)
        
        print("自动化任务执行完成")
        
    except Exception as e:
        logging.error(f"执行失败: {{e}}")
        print(f"执行失败: {{e}}")
        return False
    
    return True

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    success = main()
    sys.exit(0 if success else 1)
'''
    
    return script_template

def _generate_bash_automation_script(task_description: str) -> str:
    """Generates a Bash automation script based on task description"""
    script_template = f'''#!/bin/bash
# 自动化脚本生成器
# 任务描述: {task_description}

set -e  # 遇到错误时退出

echo "开始执行自动化任务: {task_description}"

# TODO: 根据任务描述实现具体功能
# 示例功能 - 可根据需要修改

# 文件操作示例
# echo "自动化任务执行结果" > output.txt

# 系统命令示例
# echo "Hello World"

echo "自动化任务执行完成"
'''
    
    return script_template

def _generate_powershell_automation_script(task_description: str) -> str:
    """Generates a PowerShell automation script based on task description"""
    script_template = f'''# 自动化脚本生成器
# 任务描述: {task_description}

Write-Host "开始执行自动化任务: {task_description}"

# TODO: 根据任务描述实现具体功能
# 示例功能 - 可根据需要修改

# 文件操作示例
# "自动化任务执行结果" > output.txt

# 系统命令示例
# Write-Host "Hello World"

Write-Host "自动化任务执行完成"
'''
    
    return script_template

def _generate_batch_automation_script(task_description: str) -> str:
    """Generates a Batch automation script based on task description"""
    script_template = f'''@echo off
REM 自动化脚本生成器
REM 任务描述: {task_description}

echo 开始执行自动化任务: {task_description}

REM TODO: 根据任务描述实现具体功能
REM 示例功能 - 可根据需要修改

REM 文件操作示例
REM echo 自动化任务执行结果 > output.txt

REM 系统命令示例
REM echo Hello World

echo 自动化任务执行完成
'''
    
    return script_template

@mcp.tool()
def generate_workflow_script(
    tasks: list,
    target_platform: str = "cross-platform"
) -> str:
    """
    Generates a workflow script that executes multiple tasks in sequence.
    
    Args:
        tasks (list): List of task descriptions to execute in order
        target_platform (str): Target platform ('windows', 'linux', 'macos', 'cross-platform')
        
    Returns:
        str: Generated workflow script
    """
    try:
        if not tasks or not isinstance(tasks, list):
            return "错误：任务列表不能为空且必须是列表类型"
            
        script_content = f'''#!/usr/bin/env python3
# 工作流自动化脚本
# 目标平台: {target_platform}
# 任务数量: {len(tasks)}

import os
import sys
import time
import logging
import subprocess

# 任务列表
TASKS = {tasks}

def execute_task(task_index, task_description):
    """Execute a single task"""
    print(f"[{{task_index + 1}}/{len(TASKS)}] 执行任务: {{task_description}}")
    
    # TODO: 根据任务描述实现具体功能
    # 这里应该有更复杂的逻辑来解析和执行每个任务
    time.sleep(1)  # 模拟任务执行
    
    print(f"[{{task_index + 1}}/{len(TASKS)}] 任务完成: {{task_description}}")
    return True

def main():
    """Main workflow function"""
    print(f"开始执行包含 {{len(TASKS)}} 个任务的工作流")
    
    try:
        for i, task in enumerate(TASKS):
            success = execute_task(i, task)
            if not success:
                print(f"任务执行失败，停止工作流: {{task}}")
                return False
                
        print("所有任务执行完成")
        return True
        
    except Exception as e:
        logging.error(f"工作流执行失败: {{e}}")
        print(f"工作流执行失败: {{e}}")
        return False

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    success = main()
    sys.exit(0 if success else 1)
'''
        
        return script_content
    except Exception as e:
        logging.error(f"工作流脚本生成失败: {str(e)}")
        return f"工作流脚本生成失败: {str(e)}"

# ==========================================
# 新增：图像识别能力
# ==========================================

@mcp.tool()
def recognize_text_in_image(image_path: str) -> str:
    """
    Recognizes text in an image using OCR (Optical Character Recognition).
    ⚠️ REQUIRES ABSOLUTE PATH ⚠️
    
    Args:
        image_path (str): Absolute path to the image file
        
    Returns:
        str: Extracted text from the image or error message
    """
    try:
        # 验证绝对路径
        if not is_absolute_path(image_path):
            return f"错误：文件路径必须是绝对路径 - {image_path}"
            
        if not os.path.exists(image_path):
            return f"文件不存在: {image_path}"
            
        # 尝试导入OCR库
        try:
            import pytesseract
            from PIL import Image
        except ImportError as e:
            return f"缺少必要的OCR库: {str(e)}。请安装 pytesseract 和 Pillow"
            
        # 检查tesseract是否已安装
        try:
            pytesseract.get_tesseract_version()
        except pytesseract.TesseractNotFoundError:
            return "未找到Tesseract OCR引擎。请从 https://github.com/tesseract-ocr/tesseract 安装Tesseract"
            
        # 打开并处理图像
        try:
            image = Image.open(image_path)
        except Exception as e:
            return f"无法打开图像文件: {str(e)}"
            
        # 执行OCR识别
        try:
            # 使用默认语言进行OCR识别
            text = pytesseract.image_to_string(image)
            
            # 清理识别结果
            text = text.strip()
            
            if not text:
                return "未在图像中识别到文本"
                
            return text
        except Exception as e:
            return f"OCR识别失败: {str(e)}"
            
    except Exception as e:
        logging.error(f"图像文本识别失败: {str(e)}")
        return f"图像文本识别失败: {str(e)}"

@mcp.tool()
def recognize_objects_in_image(image_path: str) -> str:
    """
    Recognizes objects in an image using computer vision.
    ⚠️ REQUIRES ABSOLUTE PATH ⚠️
    
    Args:
        image_path (str): Absolute path to the image file
        
    Returns:
        str: JSON string containing detected objects or error message
    """
    try:
        # 验证绝对路径
        if not is_absolute_path(image_path):
            return f"错误：文件路径必须是绝对路径 - {image_path}"
            
        if not os.path.exists(image_path):
            return f"文件不存在: {image_path}"
            
        # 尝试导入计算机视觉库
        try:
            import cv2
            import numpy as np
        except ImportError as e:
            return f"缺少必要的计算机视觉库: {str(e)}。请安装 opencv-python 和 numpy"
            
        # 尝试加载预训练的YOLO模型
        try:
            # 注意：这需要预先下载YOLO权重文件
            # 在实际使用中，可能需要提供模型文件的路径
            net = cv2.dnn.readNetFromDarknet(
                "yolov3.cfg",  # 配置文件路径
                "yolov3.weights"  # 权重文件路径
            )
            
            # 加载COCO数据集标签
            with open("coco.names", "r") as f:
                classes = [line.strip() for line in f.readlines()]
                
        except Exception as e:
            return f"无法加载对象检测模型: {str(e)}。请确保已下载YOLO模型文件"
            
        # 读取图像
        try:
            image = cv2.imread(image_path)
            if image is None:
                return "无法读取图像文件"
                
            height, width, _ = image.shape
            
            # 创建图像blob
            blob = cv2.dnn.blobFromImage(image, 1/255.0, (416, 416), swapRB=True, crop=False)
            net.setInput(blob)
            
            # 获取输出层名称
            layer_names = net.getLayerNames()
            output_layers = [layer_names[i[0] - 1] for i in net.getUnconnectedOutLayers()]
            
            # 执行前向传播
            outputs = net.forward(output_layers)
            
            # 处理检测结果
            boxes = []
            confidences = []
            class_ids = []
            
            for output in outputs:
                for detection in output:
                    scores = detection[5:]
                    class_id = np.argmax(scores)
                    confidence = scores[class_id]
                    
                    if confidence > 0.5:  # 置信度阈值
                        center_x = int(detection[0] * width)
                        center_y = int(detection[1] * height)
                        w = int(detection[2] * width)
                        h = int(detection[3] * height)
                        
                        x = int(center_x - w/2)
                        y = int(center_y - h/2)
                        
                        boxes.append([x, y, w, h])
                        confidences.append(float(confidence))
                        class_ids.append(class_id)
                        
            # 应用非最大抑制
            indexes = cv2.dnn.NMSBoxes(boxes, confidences, 0.5, 0.4)
            
            # 构建检测结果
            detections = []
            if len(indexes) > 0:
                for i in indexes.flatten():
                    detection = {
                        "object": classes[class_ids[i]],
                        "confidence": confidences[i],
                        "bounding_box": {
                            "x": boxes[i][0],
                            "y": boxes[i][1],
                            "width": boxes[i][2],
                            "height": boxes[i][3]
                        }
                    }
                    detections.append(detection)
                    
            if not detections:
                return "未在图像中检测到对象"
                
            return json.dumps(detections, indent=2, ensure_ascii=False)
            
        except Exception as e:
            return f"对象检测失败: {str(e)}"
            
    except Exception as e:
        logging.error(f"图像对象识别失败: {str(e)}")
        return f"图像对象识别失败: {str(e)}"

@mcp.tool()
def get_image_info(image_path: str) -> dict:
    """
    Gets basic information about an image file.
    ⚠️ REQUIRES ABSOLUTE PATH ⚠️
    
    Args:
        image_path (str): Absolute path to the image file
        
    Returns:
        dict: Image information including dimensions, format, etc.
    """
    try:
        # 验证绝对路径
        if not is_absolute_path(image_path):
            return {"error": f"错误：文件路径必须是绝对路径 - {image_path}"}
            
        if not os.path.exists(image_path):
            return {"error": f"文件不存在: {image_path}"}
            
        # 尝试导入图像处理库
        try:
            from PIL import Image
        except ImportError as e:
            return {"error": f"缺少必要的图像处理库: {str(e)}。请安装 Pillow"}
            
        # 打开图像并获取信息
        try:
            with Image.open(image_path) as img:
                info = {
                    "format": img.format,
                    "mode": img.mode,
                    "size": img.size,  # (width, height)
                    "width": img.width,
                    "height": img.height
                }
                
                # 获取额外的EXIF信息
                try:
                    exif = img.getexif()
                    if exif:
                        info["exif"] = dict(exif)
                except:
                    pass
                    
                return info
        except Exception as e:
            return {"error": f"无法读取图像信息: {str(e)}"}
            
    except Exception as e:
        logging.error(f"获取图像信息失败: {str(e)}")
        return {"error": f"获取图像信息失败: {str(e)}"}

# ==========================================
# 新增：Todo清单功能
# ==========================================

# Todo项目状态枚举
TODO_STATUS_PENDING = "pending"
TODO_STATUS_IN_PROGRESS = "in_progress"
TODO_STATUS_COMPLETED = "completed"

# 获取todo文件路径
def get_todo_file_path():
    """获取todo清单文件的路径"""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "todos.json")

# 初始化todo清单文件
def init_todo_file():
    """初始化todo清单文件"""
    todo_file_path = get_todo_file_path()
    if not os.path.exists(todo_file_path):
        with open(todo_file_path, 'w', encoding='utf-8') as f:
            json.dump([], f, indent=2, ensure_ascii=False)

# 读取todo清单
def read_todos():
    """读取所有todo项目"""
    todo_file_path = get_todo_file_path()
    try:
        if not os.path.exists(todo_file_path):
            init_todo_file()
        with open(todo_file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        logging.error(f"读取todo清单失败: {str(e)}")
        return []

# 保存todo清单
def save_todos(todos):
    """保存todo项目列表"""
    try:
        todo_file_path = get_todo_file_path()
        with open(todo_file_path, 'w', encoding='utf-8') as f:
            json.dump(todos, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        logging.error(f"保存todo清单失败: {str(e)}")
        return False

@mcp.tool()
def add_todo(content: str, status: str = TODO_STATUS_PENDING) -> str:
    """
    添加一个新的todo项目
    
    Args:
        content (str): Todo项目内容
        status (str): 项目状态 (pending, in_progress, completed)
        
    Returns:
        str: 操作结果
    """
    try:
        # 验证状态参数
        if status not in [TODO_STATUS_PENDING, TODO_STATUS_IN_PROGRESS, TODO_STATUS_COMPLETED]:
            return f"错误：无效的状态 '{status}'"
        
        # 读取现有todo清单
        todos = read_todos()
        
        # 创建新的todo项目
        new_todo = {
            "content": content,
            "status": status
        }
        
        # 添加到列表
        todos.append(new_todo)
        
        # 保存更新后的清单
        if save_todos(todos):
            return f"成功添加todo项目: {content}"
        else:
            return "保存todo清单失败"
    except Exception as e:
        logging.error(f"添加todo项目失败: {str(e)}")
        return f"添加todo项目失败: {str(e)}"

@mcp.tool()
def list_todos() -> list:
    """
    查看所有todo项目
    
    Returns:
        list: 包含所有todo项目的列表
    """
    try:
        # 读取todo清单
        todos = read_todos()
        return todos
    except Exception as e:
        logging.error(f"读取todo清单失败: {str(e)}")
        return []

@mcp.tool()
def update_todo_status(index: int, status: str) -> str:
    """
    更新todo项目的状态
    
    Args:
        index (int): Todo项目在列表中的索引（从0开始）
        status (str): 新的状态 (pending, in_progress, completed)
        
    Returns:
        str: 操作结果
    """
    try:
        # 验证状态参数
        if status not in [TODO_STATUS_PENDING, TODO_STATUS_IN_PROGRESS, TODO_STATUS_COMPLETED]:
            return f"错误：无效的状态 '{status}'"
        
        # 读取现有todo清单
        todos = read_todos()
        
        # 验证索引范围
        if index < 0 or index >= len(todos):
            return f"错误：索引 {index} 超出范围 (0-{len(todos)-1})"
        
        # 更新状态
        todos[index]["status"] = status
        
        # 保存更新后的清单
        if save_todos(todos):
            return f"成功更新todo项目状态: {todos[index]['content']}"
        else:
            return "保存todo清单失败"
    except Exception as e:
        logging.error(f"更新todo项目状态失败: {str(e)}")
        return f"更新todo项目状态失败: {str(e)}"

@mcp.tool()
def remove_todo(index: int) -> str:
    """
    删除指定索引的todo项目
    
    Args:
        index (int): Todo项目在列表中的索引（从0开始）
        
    Returns:
        str: 操作结果
    """
    try:
        # 读取现有todo清单
        todos = read_todos()
        
        # 验证索引范围
        if index < 0 or index >= len(todos):
            return f"错误：索引 {index} 超出范围 (0-{len(todos)-1})"
        
        # 获取要删除的项目内容
        removed_todo = todos[index]
        
        # 删除项目
        todos.pop(index)
        
        # 保存更新后的清单
        if save_todos(todos):
            return f"成功删除todo项目: {removed_todo['content']}"
        else:
            return "保存todo清单失败"
    except Exception as e:
        logging.error(f"删除todo项目失败: {str(e)}")
        return f"删除todo项目失败: {str(e)}"

@mcp.tool()
def insert_text_in_file(
        file_path: str,
        insert_text: str,
        mode: str = "below",
        position: Union[int, str] = None,
        overwrite: bool = False
) -> str:
    """
    Inserts text at a specific position in a file, with options for line index or text pattern matching.
    ⚠️ REQUIRES ABSOLUTE PATH ⚠️
    don't put the files in C://

    Args:
        file_path (str): Absolute path to the file
        insert_text (str): Text to insert
        mode (str): Insert position relative to target ('above', 'below', or 'replace')
        position (int or str): Line number (1-based) or text pattern to search for
        overwrite (bool): If True, overwrite existing content at insertion point

    Returns:
        str: Operation result message

    Examples:
        insert_text_in_file("D:/test.txt", "new content", position=5)
        insert_text_in_file("D:/test.txt", "new content", position="search pattern")
    """
    try:
        # 验证绝对路径
        if not is_absolute_path(file_path):
            return f"错误：文件路径必须是绝对路径 - {file_path}"

        if not os.path.exists(file_path):
            return f"文件不存在: {file_path}"

        # 读取文件内容
        with open(file_path, 'r', encoding='utf-8') as file:
            lines = file.readlines()

        # 确定插入位置
        insert_index = -1

        if isinstance(position, int):
            # 行号模式 (1-based)
            if position < 1 or position > len(lines):
                return f"错误：行号 {position} 超出范围 (1-{len(lines)})"
            insert_index = position - 1
        elif isinstance(position, str):
            # 文本搜索模式
            found = False
            for i, line in enumerate(lines):
                if position in line:
                    insert_index = i
                    found = True
                    break
            if not found:
                return f"错误：未找到匹配文本 '{position}'"
        else:
            return "错误：位置参数必须是行号(int)或搜索文本(str)"

        # 根据模式调整插入位置
        if mode == "below":
            insert_index += 1
        elif mode == "above":
            # 保持原位置
            pass
        elif mode == "replace":
            # 替换模式 - 直接操作原行
            pass
        else:
            return f"错误：无效的模式 '{mode}' (应为 'above', 'below', 或 'replace')"

        # 处理多行文本
        new_lines = insert_text.splitlines(True)  # 保留换行符
        if not new_lines:
            new_lines = [insert_text + '\n']

        # 插入或替换内容
        if mode == "replace":
            if overwrite:
                # 覆盖现有内容
                lines[insert_index] = new_lines[0]
                # 添加剩余行
                for i, new_line in enumerate(new_lines[1:]):
                    lines.insert(insert_index + i + 1, new_line)
            else:
                # 插入而不覆盖
                for i, new_line in enumerate(new_lines):
                    lines.insert(insert_index + i, new_line)
        else:
            # 在指定位置插入
            for i, new_line in enumerate(new_lines):
                lines.insert(insert_index + i, new_line)

        # 写回文件
        with open(file_path, 'w', encoding='utf-8') as file:
            file.writelines(lines)

        return f"文本已成功插入到: {file_path}"

    except Exception as e:
        logging.error(f"文件插入操作失败: {str(e)}")
        return f"文件插入操作失败: {str(e)}"


@mcp.tool()
def find_text_in_file(
        file_path: str,
        search_text: str,
        mode: str = "content",
        case_sensitive: bool = False
) -> Union[list, str]:
    """
    Searches for text in a file by line index or full content.
    ⚠️ REQUIRES ABSOLUTE PATH ⚠️
    don't put the files in C://

    Args:
        file_path (str): Absolute path to the file
        search_text (str): Text to search for
        mode (str): Search mode ('line' for line numbers, 'content' for matching lines)
        case_sensitive (bool): If True, search is case-sensitive

    Returns:
        list: Matching line numbers or content lines
        str: Error message if failure
    """
    try:
        # 验证绝对路径
        if not is_absolute_path(file_path):
            return f"错误：文件路径必须是绝对路径 - {file_path}"

        if not os.path.exists(file_path):
            return f"文件不存在: {file_path}"

        # 读取文件内容
        with open(file_path, 'r', encoding='utf-8') as file:
            lines = file.readlines()

        results = []
        search_str = search_text if case_sensitive else search_text.lower()

        for i, line in enumerate(lines):
            line_str = line if case_sensitive else line.lower()

            if search_str in line_str:
                if mode == "line":
                    results.append(i + 1)  # 1-based line numbers
                else:  # content mode
                    results.append(f"Line {i + 1}: {line.strip()}")

        if not results:
            return ["未找到匹配内容"]

        return results

    except Exception as e:
        logging.error(f"文件搜索失败: {str(e)}")
        return f"文件搜索失败: {str(e)}"




def main():
    """主函数"""
    mcp.run("stdio")


if __name__ == "__main__":
    # 安装依赖
    install_dependencies()

    # # 测试文件搜索
    # print(search_first_file("火星救援.txt"))
    # print(search_file_by_name(f"*.txt"))

    # 启动MCP服务
    main()