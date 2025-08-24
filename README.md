# MCP Service based on MCP Library
# 基于MCP库的MCP服务

This is a Python-based Model Context Protocol (MCP) server implementation that provides system-level tools and file operations.
这是一个用Python实现的MCP（Model Context Protocol）服务器，提供系统级工具和文件操作功能。

## Features | 功能特性

- File search using Everything SDK (Windows) with fallback mechanisms
- System control functions (volume, brightness, WiFi, applications)
- File operations (create, read, write, delete, backup, insert/find text)
- Script execution support (Python, BAT, Shell, PowerShell)
- Cross-platform compatibility (with Windows-specific optimizations)
- MCP service configuration management via JSON config file
- Text-to-speech (TTS) functionality with audio playback
- Automatic dependency installation for required tools
- Todo list management functionality (add, view, update, remove todo items)
- Image recognition capabilities (OCR and object detection)

- 使用Everything SDK进行文件搜索（Windows）及备用机制
- 系统控制功能（音量、亮度、WiFi、应用程序）
- 文件操作（创建、读取、写入、删除、备份、插入/查找文本）
- 脚本执行支持（Python、BAT、Shell、PowerShell）
- 跨平台兼容性（针对Windows进行了优化）
- 通过JSON配置文件管理MCP服务
- 文本转语音（TTS）功能及音频播放
- 自动安装所需工具的依赖项
- 待办事项管理功能（添加、查看、更新、删除待办事项）
- 图像识别能力（OCR和对象检测）

## Main Components | 主要组件

1. `tool.py` - Core MCP server with comprehensive system tools
   核心MCP服务器，包含全面的系统工具
2. `enhanced_client.py` - Enhanced MCP client with configuration support
   增强版MCP客户端，支持配置文件
3. `main.py` - PyQt6 graphical user interface client
   PyQt6图形用户界面客户端
4. `mcp_config.json` - Configuration file for external MCP services
   MCP服务配置文件

## Development Environment Requirements | 开发环境要求

- Python 3.12+
- uv package manager (recommended)
- Python 3.12+
- uv包管理器（推荐）

## Installation | 安装

Install dependencies using uv:
使用uv安装依赖：

```bash
uv sync
```

## Running the Application | 运行方式

### Start the Server | 启动服务器
```bash
uv run tool.py
```

### Run Command-line Client | 运行命令行客户端
```bash
uv run enhanced_client.py
```

### Run GUI Client | 运行GUI客户端
```bash
uv run main.py
```

## Dependencies | 依赖项

The project requires Python 3.12+ and the following key dependencies:
本项目需要Python 3.12+及以下关键依赖：

- anthropic>=0.64.0
- gtts>=2.5.4
- mcp>=1.13.0
- openai>=1.100.1
- pyaudio>=0.2.14
- pydub>=0.25.1
- pygame>=2.6.1
- pyqt6>=6.9.1
- python-dotenv>=1.1.1

Dependencies are managed through pyproject.toml with uv package manager.
依赖项通过pyproject.toml和uv包管理器进行管理。

## Architecture | 架构

The MCP server is built using the FastMCP framework. Tools are defined as functions decorated with `@mcp.tool()`. The server communicates via stdio protocol with clients.
MCP服务器基于FastMCP框架构建。工具被定义为使用`@mcp.tool()`装饰器的函数。服务器通过stdio协议与客户端通信。

### Core Components | 核心组件

1. **Main Server (`tool.py`)**: Contains all tool implementations organized in sections:
   **主服务器 (`tool.py`)**: 包含所有工具实现，按以下部分组织：
   - System control tools (volume, brightness, WiFi, etc.) - Windows-specific
     系统控制工具（音量、亮度、WiFi等）- 仅限Windows
   - File operations with validation for absolute paths
     带有绝对路径验证的文件操作
   - Everything SDK integration for fast file search on Windows
     Everything SDK集成，用于在Windows上快速文件搜索
   - Text manipulation and insertion tools
     文本操作和插入工具
   - Text-to-speech functionality
     文本转语音功能
   - Todo list management functionality
     Todo清单管理功能
   - MCP service configuration management
     MCP服务配置管理
   - Image recognition capabilities
     图像识别能力

2. **Enhanced Client (`enhanced_client.py`)**:
   **增强客户端 (`enhanced_client.py`)**:
   - Connects to MCP servers via stdio transport
     通过stdio传输连接到MCP服务器
   - Integrates with ModelScope Qwen3-235B model
     与ModelScope Qwen3-235B模型集成
   - Implements user confirmation for tool calls
     实现工具调用的用户确认
   - Supports configuration-based server connections
     支持通过配置文件连接多个MCP服务

3. **GUI Client (`main.py`)**:
   **GUI客户端 (`main.py`)**:
   - PyQt6-based graphical interface
     基于PyQt6构建的图形界面
   - Connection management support
     支持连接管理
   - Tool visualization and whitelist management
     工具可视化和白名单管理
   - Integrated chat interface
     集成聊天界面
   - Comprehensive logging system
     全面的日志系统

## Important Notes | 重要说明

- Many functions require absolute file paths for security
  许多函数需要绝对文件路径以确保安全性
- Windows-specific features use ctypes and Windows API calls
  Windows特定功能使用ctypes和Windows API调用
- The server automatically installs dependencies like nircmd and Everything portable
  服务器会自动安装依赖项，如nircmd和Everything portable
- File operations include comprehensive error handling and logging
  文件操作包含全面的错误处理和日志记录
- Text-to-speech functionality uses gTTS with pydub for audio playback
  文本转语音功能使用gTTS和pydub进行音频播放

## MCP Service Configuration | MCP服务配置

The MCP server supports external service configuration through a JSON file (`mcp_config.json`). This allows dynamic management of external MCP services that the server can connect to.
MCP服务器支持通过JSON文件（`mcp_config.json`）进行外部服务配置。这允许动态管理服务器可以连接的外部MCP服务。

### Configuration File Format | 配置文件格式

```json
{
  "mcpServers": {
    "service_name": {
      "type": "stdio",
      "command": "uv",
      "args": ["run", "tool.py"]
    }
  }
}
```

## Todo List Management | 待办事项管理

The MCP server includes comprehensive todo list management functionality. This feature allows users to create, view, update, and delete todo items with different status states (pending, in_progress, completed).
MCP服务器现在包含全面的待办事项管理功能。此功能允许用户创建、查看、更新和删除具有不同状态（待处理、进行中、已完成）的待办事项。

### Available Tools | 可用工具

- `add_todo(content, status)` - Add a new todo item with specified content and status
  `add_todo(content, status)` - 添加具有指定内容和状态的新待办事项
- `list_todos()` - Retrieve all todo items
  `list_todos()` - 检索所有待办事项
- `update_todo_status(index, status)` - Update the status of a todo item by index
  `update_todo_status(index, status)` - 按索引更新待办事项的状态
- `remove_todo(index)` - Remove a todo item by index
  `remove_todo(index)` - 按索引删除待办事项

## GUI Client | GUI客户端

The GUI client is built with PyQt6 and provides a user-friendly interface for:
GUI客户端基于PyQt6构建，提供用户友好的界面：

- Connecting to MCP servers
  连接到MCP服务器
- Viewing available tools
  查看可用工具
- Sending messages to the AI
  向AI发送消息
- Managing tool whitelists
  管理工具白名单
- Viewing logs and debugging information
  查看日志和调试信息

### Running the GUI Client | 运行GUI客户端
```bash
uv run main.py
```