# MCP Server

这是一个用Python实现的MCP（Model Context Protocol）服务器，提供系统级工具和文件操作功能。

## 功能特性

- 使用Everything SDK进行文件搜索（Windows）及备用机制
- 系统控制功能（音量、亮度、WiFi、应用程序）
- 文件操作（创建、读取、写入、删除、备份、插入/查找文本）
- 脚本执行支持（Python、BAT、Shell、PowerShell）
- 跨平台兼容性（针对Windows进行了优化）
- 通过JSON配置文件管理MCP服务
- 文本转语音（TTS）功能及音频播放
- 自动安装所需工具的依赖项
- 待办事项管理功能（添加、查看、更新、删除待办事项）

## 主要组件

1. `tool.py` - 核心MCP服务器，包含全面的系统工具
2. `mcp_server.py` - 以stdio模式运行MCP服务器的主入口点
3. `client.py` - 连接和与MCP服务器交互的客户端
4. `simple_server.py` - 最小化的MCP服务器示例
5. `mcp_protocol_parser.py` - 用于解析和处理Model Context Protocol消息的工具
6. `main.py` - PyQt6图形用户界面客户端

## 开发命令

### 运行服务器
```bash
python mcp_server.py
```

### 运行客户端
```bash
python client.py tool.py
```

### 运行GUI客户端
```bash
python main.py
```

### 运行测试
```bash
python test_mcp.py
python test_tool.py
```

## 依赖项

本项目需要Python 3.12+及以下关键依赖：
- anthropic>=0.64.0
- gtts>=2.5.4
- mcp>=1.13.0
- openai>=1.100.1
- pyaudio>=0.2.14
- pydub>=0.25.1
- pygame>=2.6.1
- python-dotenv>=1.1.1

依赖项通过pyproject.toml和uv包管理器进行管理。

## 架构

MCP服务器基于FastMCP框架构建。工具被定义为使用`@mcp.tool()`装饰器的函数。服务器通过stdio协议与客户端通信。

### 核心组件

1. **主服务器 (`tool.py`)**: 包含所有工具实现，按以下部分组织：
   - 系统控制工具（音量、亮度、WiFi等）- 仅限Windows
   - 带有绝对路径验证的文件操作
   - Everything SDK集成，用于在Windows上快速文件搜索
   - 文本操作和插入工具
   - 文本转语音功能

2. **客户端 (`client.py`)**: 
   - 通过stdio传输连接到MCP服务器
   - 与ModelScope Qwen3-235B模型集成
   - 实现工具调用的用户确认
   - 支持音频响应播放

3. **协议解析器 (`mcp_protocol_parser.py`)**:
   - 符合JSON-RPC 2.0的消息解析
   - 自动消息类型检测
   - 消息检查的辅助方法

## 重要说明

- 许多函数需要绝对文件路径以确保安全性
- Windows特定功能使用ctypes和Windows API调用
- 服务器会自动安装依赖项，如nircmd和Everything portable
- 文件操作包含全面的错误处理和日志记录
- 文本转语音功能使用gTTS和pydub进行音频播放

## MCP服务配置

MCP服务器支持通过JSON文件（`mcp_config.json`）进行外部服务配置。这允许动态管理服务器可以连接的外部MCP服务。

### 配置文件格式

```json
{
  "mcpServers": {
    "service_name": {
      "type": "sse",
      "url": "https://example.com/sse"
    }
  }
}
```

## 待办事项管理

MCP服务器现在包含全面的待办事项管理功能。此功能允许用户创建、查看、更新和删除具有不同状态（待处理、进行中、已完成）的待办事项。

### 可用工具

- `add_todo(content, status)` - 添加具有指定内容和状态的新待办事项
- `list_todos()` - 检索所有待办事项
- `update_todo_status(index, status)` - 按索引更新待办事项的状态
- `remove_todo(index)` - 按索引删除待办事项

## GUI客户端

GUI客户端基于PyQt6构建，提供用户友好的界面：

- 连接到MCP服务器
- 查看可用工具
- 向AI发送消息
- 管理工具白名单
- 查看日志和调试信息

### 运行GUI客户端
```bash
python main.py
```

---

# MCP Server

This is an MCP (Model Context Protocol) server implementation in Python that provides system-level tools and file operations.

## Features

- File search using Everything SDK (Windows) with fallback mechanisms
- System control functions (volume, brightness, WiFi, applications)
- File operations (create, read, write, delete, backup, insert/find text)
- Script execution support (Python, BAT, Shell, PowerShell)
- Cross-platform compatibility (with Windows-specific optimizations)
- MCP service configuration management via JSON config file
- Text-to-speech (TTS) functionality with audio playback
- Automatic dependency installation for required tools
- Todo list management functionality (add, view, update, remove todo items)

## Main Components

1. `tool.py` - Core MCP server with comprehensive system tools
2. `mcp_server.py` - Main entry point to run the MCP server in stdio mode
3. `client.py` - Client to connect to and interact with MCP servers
4. `simple_server.py` - Minimal example MCP server
5. `mcp_protocol_parser.py` - Utilities for parsing and handling Model Context Protocol messages
6. `main.py` - PyQt6 graphical user interface client

## Development Commands

### Running the Server
```bash
python mcp_server.py
```

### Running the Client
```bash
python client.py tool.py
```

### Running the GUI Client
```bash
python main.py
```

### Running Tests
```bash
python test_mcp.py
python test_tool.py
```

## Dependencies

The project requires Python 3.12+ and the following key dependencies:
- anthropic>=0.64.0
- gtts>=2.5.4
- mcp>=1.13.0
- openai>=1.100.1
- pyaudio>=0.2.14
- pydub>=0.25.1
- pygame>=2.6.1
- python-dotenv>=1.1.1

Dependencies are managed through pyproject.toml with uv package manager.

## Architecture

The MCP server is built using the FastMCP framework. Tools are defined as functions decorated with `@mcp.tool()`. The server communicates via stdio protocol with clients.

### Core Components

1. **Main Server (`tool.py`)**: Contains all tool implementations organized in sections:
   - System control tools (volume, brightness, WiFi, etc.) - Windows-specific
   - File operations with validation for absolute paths
   - Everything SDK integration for fast file search on Windows
   - Text manipulation and insertion tools
   - Text-to-speech functionality

2. **Client (`client.py`)**: 
   - Connects to MCP servers via stdio transport
   - Integrates with ModelScope Qwen3-235B model
   - Implements user confirmation for tool calls
   - Supports audio response playback

3. **Protocol Parser (`mcp_protocol_parser.py`)**:
   - JSON-RPC 2.0 compliant message parsing
   - Automatic message type detection
   - Helper methods for message inspection

## Important Notes

- Many functions require absolute file paths for security
- Windows-specific features use ctypes and Windows API calls
- The server automatically installs dependencies like nircmd and Everything portable
- File operations include comprehensive error handling and logging
- Text-to-speech functionality uses gTTS with pydub for audio playback

## MCP Service Configuration

The MCP server supports external service configuration through a JSON file (`mcp_config.json`). This allows dynamic management of external MCP services that the server can connect to.

### Configuration File Format

```json
{
  "mcpServers": {
    "service_name": {
      "type": "sse",
      "url": "https://example.com/sse"
    }
  }
}
```

## Todo List Management

The MCP server now includes comprehensive todo list management functionality. This feature allows users to create, view, update, and delete todo items with different status states (pending, in_progress, completed).

### Available Tools

- `add_todo(content, status)` - Add a new todo item with specified content and status
- `list_todos()` - Retrieve all todo items
- `update_todo_status(index, status)` - Update the status of a todo item by index
- `remove_todo(index)` - Remove a todo item by index

## GUI Client

The GUI client is built with PyQt6 and provides a user-friendly interface for:

- Connecting to MCP servers
- Viewing available tools
- Sending messages to the AI
- Managing tool whitelists
- Viewing logs and debugging information

### Running the GUI Client
```bash
python main.py
```