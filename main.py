#!/usr/bin/env python3
"""
重构的MCP客户端PyQt6 UI界面
基于client.py的连接和AI响应处理逻辑
"""
import asyncio
import sys
import json
import os
from contextlib import AsyncExitStack
from typing import Optional, Dict, Any, List
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QPushButton, QTextEdit, QLineEdit, QLabel, QComboBox, QTableWidget,
    QTableWidgetItem, QTabWidget, QGroupBox, QCheckBox, QMessageBox,
    QSplitter, QFileDialog, QInputDialog, QProgressBar, QHeaderView
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QObject, QTimer, pyqtSlot
from PyQt6.QtGui import QFont, QTextCursor, QColor

# 添加当前目录到Python路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from enhanced_client import EnhancedMCPClient as MCPClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openai import OpenAI


class MCPWorker(QObject):
    """MCP工作线程，用于处理异步操作"""
    connected = pyqtSignal(str)  # 服务器连接成功信号
    connection_failed = pyqtSignal(str)  # 连接失败信号
    tool_list_updated = pyqtSignal(list)  # 工具列表更新信号
    response_received = pyqtSignal(str)  # 收到响应信号
    log_message = pyqtSignal(str, str)  # 日志消息信号 (message, level)
    tool_confirmation_needed = pyqtSignal(str, dict)  # 需要工具确认信号
    progress_update = pyqtSignal(str, int)  # 进度更新信号 (message, percentage)
    
    def __init__(self):
        super().__init__()
        self.client = MCPClient()
        self.loop = None
        self.running = False
        self.connection_timeout = 90.0  # 连接超时时间（秒）
        
    def start_loop(self):
        """启动事件循环"""
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.running = True
        self.loop.run_forever()
        
    def stop_loop(self):
        """停止事件循环"""
        if self.loop and self.running:
            self.running = False
            self.loop.call_soon_threadsafe(self.loop.stop)
            
    def connect_to_server(self, server_name: str = None, connect_all: bool = False):
        """连接到服务器"""
        if not self.running or not self.loop:
            self.log_message.emit("工作线程未启动", "ERROR")
            from concurrent.futures import Future
            future = Future()
            future.set_result(False)
            return future
            
        # 使用future来等待异步操作完成
        from concurrent.futures import Future
        future = Future()
            
        async def run_async():
            try:
                # 加载配置
                self.client.load_mcp_config()
                self.log_message.emit(f"加载配置完成，发现 {len(self.client.mcp_servers)} 个服务器", "INFO")
                
                if server_name:
                    # 连接到指定服务器
                    self.log_message.emit(f"正在连接到服务器: {server_name}", "INFO")
                    await asyncio.wait_for(
                        self.client.connect_to_server(server_name=server_name),
                        timeout=self.connection_timeout
                    )
                else:
                    # 连接到所有配置的服务器
                    self.log_message.emit("正在连接到所有配置的服务器", "INFO")
                    await asyncio.wait_for(
                        self.client.connect_to_server(connect_all=connect_all),
                        timeout=self.connection_timeout
                    )
                
                # 发送连接成功信号
                self.connected.emit(f"成功连接到服务器: {server_name if server_name else '所有服务器'}")
                
                # 获取工具列表并发送信号
                self.log_message.emit(f"客户端会话数量: {len(self.client.sessions)}", "INFO")
                if self.client.sessions:
                    # 收集所有服务器的工具
                    tool_list = []
                    session_count = len(self.client.sessions)
                    self.log_message.emit(f"需要从 {session_count} 个会话中获取工具列表", "INFO")
                    
                    # 显示进度
                    self.progress_update.emit("正在获取工具列表...", 0)
                    
                    session_names = list(self.client.sessions.keys())
                    for i, srv_name in enumerate(session_names):
                        try:
                            self.log_message.emit(f"正在从服务器 {srv_name} 获取工具列表...", "INFO")
                            # 更新进度
                            progress = int((i / len(session_names)) * 100)
                            self.progress_update.emit(f"正在从服务器 {srv_name} 获取工具列表...", progress)
                            
                            # 为list_tools调用添加超时
                            session = self.client.sessions[srv_name]
                            tools_result = await asyncio.wait_for(
                                session.list_tools(),
                                timeout=self.connection_timeout
                            )
                            tool_count = len(tools_result.tools)
                            self.log_message.emit(f"从服务器 {srv_name} 获取到 {tool_count} 个工具", "INFO")
                            
                            # 为工具名称添加服务器前缀以区分不同服务器的同名工具
                            for t in tools_result.tools:
                                tool_name = f"{srv_name}__{t.name}" if session_count > 1 else t.name
                                tool_list.append({
                                    "name": tool_name,
                                    "server": srv_name,
                                    "description": t.description
                                })
                                self.log_message.emit(f"添加工具: {tool_name}", "INFO")
                                
                        except asyncio.TimeoutError:
                            self.log_message.emit(f"从服务器 {srv_name} 获取工具列表超时", "WARNING")
                        except Exception as e:
                            self.log_message.emit(f"从服务器 {srv_name} 获取工具列表时出错: {e}", "ERROR")
                            import traceback
                            self.log_message.emit(f"详细错误信息: {traceback.format_exc()}", "DEBUG")
                    
                    self.log_message.emit(f"总共收集到 {len(tool_list)} 个工具", "INFO")
                    self.log_message.emit(f"准备发送工具列表更新信号", "INFO")
                    self.tool_list_updated.emit(tool_list)
                    self.log_message.emit(f"已发送工具列表更新信号", "INFO")
                    self.progress_update.emit("工具列表获取完成", 100)
                else:
                    self.log_message.emit("未连接到任何服务器会话", "WARNING")
                    self.tool_list_updated.emit([])
                    self.progress_update.emit("未连接到服务器", 100)
                
                # 标记操作完成
                future.set_result(True)
                self.log_message.emit("连接服务器操作完成", "INFO")
                    
            except asyncio.TimeoutError:
                error_msg = f"连接服务器超时 ({self.connection_timeout}秒)"
                self.connection_failed.emit(error_msg)
                self.log_message.emit(f"连接服务器时出错: {error_msg}", "ERROR")
                self.progress_update.emit("连接超时", 100)
                future.set_result(False)
            except Exception as e:
                self.connection_failed.emit(str(e))
                self.log_message.emit(f"连接服务器时出错: {str(e)}", "ERROR")
                import traceback
                self.log_message.emit(f"详细错误信息: {traceback.format_exc()}", "DEBUG")
                self.progress_update.emit("连接失败", 100)
                future.set_result(False)
        
        # 在事件循环中运行
        if self.loop.is_running():
            asyncio.run_coroutine_threadsafe(run_async(), self.loop)
        else:
            self.log_message.emit("事件循环未运行", "ERROR")
            future.set_result(False)
            
        return future
            
    def send_message(self, message: str):
        """发送消息"""
        if not self.running or not self.loop:
            self.log_message.emit("工作线程未启动", "ERROR")
            return
            
        # 使用future来等待异步操作完成
        from concurrent.futures import Future
        future = Future()
            
        async def run_async():
            try:
                # 处理特殊命令
                if message.startswith("/whitelist"):
                    parts = message.split()
                    if len(parts) >= 2:
                        command = parts[1]
                        if command == "add" and len(parts) >= 3:
                            tool_name = " ".join(parts[2:])
                            self.client.add_to_whitelist(tool_name)
                            self.log_message.emit(f"已将 '{tool_name}' 添加到白名单", "INFO")
                            self.response_received.emit(f"已将 '{tool_name}' 添加到白名单")
                        elif command == "remove" and len(parts) >= 3:
                            tool_name = " ".join(parts[2:])
                            self.client.remove_from_whitelist(tool_name)
                            self.log_message.emit(f"已从白名单中移除 '{tool_name}'", "INFO")
                            self.response_received.emit(f"已从白名单中移除 '{tool_name}'")
                        elif command == "list":
                            self.client.list_whitelist()
                            # 显示白名单内容
                            whitelist_content = "白名单中的工具:\n" + "\n".join(self.client.whitelist)
                            self.response_received.emit(whitelist_content)
                        else:
                            error_msg = "无效的白名单命令。使用 /whitelist add <tool_name>、/whitelist remove <tool_name> 或 /whitelist list"
                            self.log_message.emit(error_msg, "ERROR")
                            self.response_received.emit(error_msg)
                    else:
                        error_msg = "无效的白名单命令。使用 /whitelist add <tool_name>、/whitelist remove <tool_name> 或 /whitelist list"
                        self.log_message.emit(error_msg, "ERROR")
                        self.response_received.emit(error_msg)
                else:
                    # 处理普通消息
                    self.progress_update.emit("正在处理请求...", 50)
                    response = await self.process_query(message)
                    self.response_received.emit(response)
                    self.progress_update.emit("请求处理完成", 100)
                
                # 标记操作完成
                future.set_result(True)
            except Exception as e:
                error_msg = f"发送消息时出错: {str(e)}"
                self.log_message.emit(error_msg, "ERROR")
                self.response_received.emit(error_msg)
                self.progress_update.emit("处理失败", 100)
                future.set_result(False)
                
        # 在事件循环中运行
        if self.loop.is_running():
            asyncio.run_coroutine_threadsafe(run_async(), self.loop)
        else:
            self.log_message.emit("事件循环未运行", "ERROR")
            future.set_result(False)
            
        return future

    async def process_query(self, query: str) -> str:
        """处理查询请求，基于client.py的实现"""
        messages = [{"role": "user", "content": query}]

        # 收集所有服务器的工具
        available_tools = []
        
        # 如果有会话，添加所有会话的工具
        if self.client.sessions:
            for session_name, session in self.client.sessions.items():
                try:
                    tools = (await session.list_tools()).tools
                    for t in tools:
                        # 为工具名称添加服务器前缀以避免冲突
                        tool_name = f"{session_name}__{t.name}" if len(self.client.sessions) > 1 else t.name
                        available_tools.append({
                            "name": tool_name, 
                            "description": f"[{session_name}] {t.description}", 
                            "inputSchema": t.inputSchema,
                            "session": session,  # 记录会话
                            "server_name": session_name,  # 记录服务器名称
                            "original_name": t.name  # 原始工具名称
                        })
                        self.log_message.emit(f"添加工具: {tool_name}", "INFO")
                except Exception as e:
                    self.log_message.emit(f"获取会话 {session_name} 的工具失败: {e}", "ERROR")
                    import traceback
                    self.log_message.emit(f"详细错误信息: {traceback.format_exc()}", "DEBUG")
        
        # 如果有多个会话，添加所有会话的工具
        if hasattr(self.client, 'all_sessions') and self.client.all_sessions:
            for session_info in self.client.all_sessions:
                try:
                    session = session_info['session']
                    tools = (await session.list_tools()).tools
                    for t in tools:
                        # 为工具名称添加服务器前缀以避免冲突
                        tool_name = f"{session_info['name']}_{t.name}"
                        available_tools.append({
                            "name": tool_name,
                            "description": f"[{session_info['name']}] {t.description}", 
                            "inputSchema": t.inputSchema,
                            "session": session,  # 记录会话
                            "original_name": t.name  # 原始工具名称
                        })
                except Exception as e:
                    self.log_message.emit(f"获取会话 {session_info['name']} 的工具失败: {e}", "ERROR")

        # 转换工具格式以匹配OpenAI格式
        openai_tools = []
        for tool in available_tools:
            openai_tools.append({
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool["description"],
                    "parameters": tool["inputSchema"]
                }
            })

        response = self.client.client.chat.completions.create(
            model="Qwen/Qwen3-235B-A22B-Instruct-2507",
            max_tokens=1000,
            messages=messages,
            tools=openai_tools if openai_tools else None,
        )

        final_text = []
        # 用于跟踪已添加的内容，防止重复
        added_content = set()

        while True:
            choice = response.choices[0]
            message = choice.message
            
            # 添加文本响应（去重）
            if message.content:
                # 使用内容的哈希值来检查是否已添加
                content_hash = hash(message.content.strip())
                if content_hash not in added_content:
                    final_text.append(message.content)
                    added_content.add(content_hash)

            # 处理工具调用
            if message.tool_calls:
                # 创建助手消息以跟踪工具调用
                assistant_message = {
                    "role": "assistant",
                    "content": message.content or "",
                    "tool_calls": []
                }
                
                for tool_call in message.tool_calls:
                    tool_name = tool_call.function.name
                    try:
                        tool_args = json.loads(tool_call.function.arguments)
                    except json.JSONDecodeError:
                        tool_args = {}

                    try:
                        # 找到对应的工具和会话
                        target_session = None
                        original_tool_name = tool_name
                        
                        # 查找工具对应的会话
                        for tool in available_tools:
                            if tool["name"] == tool_name:
                                target_session = tool["session"]
                                if "original_name" in tool:
                                    original_tool_name = tool["original_name"]
                                break
                        
                        # 如果没有找到特定会话，使用主会话
                        if target_session is None:
                            target_session = self.client.session

                        # 检查是否在白名单中
                        if tool_name in self.client.whitelist:
                            self.log_message.emit(f"工具 '{tool_name}' 在白名单中，自动执行", "INFO")
                            accepted = True
                            reject_reason = ""
                        else:
                            # 发送工具确认信号到GUI
                            self.tool_confirmation_needed.emit(tool_name, tool_args)
                            # 等待用户确认（这里简化处理，实际应该等待GUI响应）
                            accepted = True  # 简化处理，实际应该等待用户确认
                            reject_reason = ""
                        
                        if accepted:
                            result = await target_session.call_tool(original_tool_name, tool_args)
                            
                            # 添加工具调用到助手消息
                            assistant_message["tool_calls"].append({
                                "id": tool_call.id,
                                "type": "function",
                                "function": {
                                    "name": tool_name,
                                    "arguments": tool_call.function.arguments
                                }
                            })
                            
                            # 添加工具结果
                            tool_content = ""
                            if hasattr(result, 'content') and result.content:
                                if isinstance(result.content, list):
                                    for content_block in result.content:
                                        if hasattr(content_block, 'text'):
                                            tool_content += content_block.text
                                        else:
                                            tool_content += str(content_block)
                                else:
                                    tool_content = str(result.content)
                            elif hasattr(result, 'structuredContent') and result.structuredContent:
                                tool_content = str(result.structuredContent)
                            else:
                                tool_content = str(result)
                            
                            messages.append(
                                {
                                    "role": "tool",
                                    "tool_call_id": tool_call.id,
                                    "content": tool_content,
                                }
                            )
                        else:
                            # 用户拒绝了工具调用
                            reject_msg = f"用户拒绝调用工具 {tool_name}，原因: {reject_reason}"
                            final_text.append(f"[拒绝调用工具 {tool_name}]")
                            
                            # 添加助手消息
                            messages.append({"role": "assistant", "content": message.content or "", "tool_calls": [tool_call]})
                            
                            # 添加拒绝消息
                            messages.append(
                                {
                                    "role": "tool",
                                    "tool_call_id": tool_call.id,
                                    "content": reject_msg,
                                }
                            )
                    except Exception as e:
                        error_msg = f"工具调用错误: {str(e)}"
                        final_text.append(error_msg)
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "content": error_msg,
                            }
                        )
                
                # 将助手消息添加到消息历史中（在处理完所有工具调用后）
                if assistant_message["tool_calls"]:
                    messages.append(assistant_message)

                # 再次请求模型
                response = self.client.client.chat.completions.create(
                    model="Qwen/Qwen3-235B-A22B-Instruct-2507",
                    max_tokens=1000,
                    messages=messages,
                    tools=openai_tools if openai_tools else None,
                )
                
                # 添加新一轮响应（去重）
                if response.choices[0].message.content:
                    content_hash = hash(response.choices[0].message.content.strip())
                    if content_hash not in added_content:
                        final_text.append(response.choices[0].message.content)
                        added_content.add(content_hash)
            else:
                # 没有 tool_use，结束循环
                break

        return "\n".join(final_text)

    def add_to_whitelist(self, tool_name: str):
        """添加工具到白名单"""
        self.client.add_to_whitelist(tool_name)
        self.log_message.emit(f"已将 '{tool_name}' 添加到白名单", "INFO")
        
    def remove_from_whitelist(self, tool_name: str):
        """从白名单移除工具"""
        self.client.remove_from_whitelist(tool_name)
        self.log_message.emit(f"已从白名单中移除 '{tool_name}'", "INFO")
        
    def get_whitelist(self) -> list:
        """获取白名单列表"""
        return self.client.whitelist.copy()


class MCPMainWindow(QMainWindow):
    """MCP主窗口"""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MCP 客户端")
        self.setGeometry(100, 100, 1200, 800)
        
        # 创建工作线程
        self.worker_thread = QThread()
        self.worker = MCPWorker()
        self.worker.moveToThread(self.worker_thread)
        self.worker_thread.started.connect(self.worker.start_loop)
        
        # 连接信号
        self.worker.connected.connect(self.on_connected)
        self.worker.connection_failed.connect(self.on_connection_failed)
        self.worker.tool_list_updated.connect(self.on_tool_list_updated)
        self.worker.response_received.connect(self.on_response_received)
        self.worker.log_message.connect(self.on_log_message)
        self.worker.tool_confirmation_needed.connect(self.on_tool_confirmation_needed)
        self.worker.progress_update.connect(self.on_progress_update)
        
        # 启动工作线程
        self.worker_thread.start()
        
        # 创建UI
        self.create_ui()
        
        # 加载配置
        self.load_config()
        
        # 自动连接所有服务器
        QTimer.singleShot(1000, self.auto_connect_all_servers)  # 延迟1秒连接，确保UI初始化完成
        
    def create_ui(self):
        """创建用户界面"""
        # 创建中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 创建主布局
        main_layout = QVBoxLayout(central_widget)
        
        # 创建选项卡
        tab_widget = QTabWidget()
        main_layout.addWidget(tab_widget)
        
        # 创建聊天选项卡
        chat_tab = self.create_chat_tab()
        tab_widget.addTab(chat_tab, "聊天")
        
        # 创建服务器选项卡
        server_tab = self.create_server_tab()
        tab_widget.addTab(server_tab, "服务器")
        
        # 创建白名单选项卡
        whitelist_tab = self.create_whitelist_tab()
        tab_widget.addTab(whitelist_tab, "白名单")
        
        # 创建日志选项卡
        log_tab = self.create_log_tab()
        tab_widget.addTab(log_tab, "日志")
        
        # 创建状态栏
        self.statusBar().showMessage("就绪")
        
        # 添加进度条到状态栏
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setFixedWidth(200)
        self.statusBar().addPermanentWidget(self.progress_bar)
        
    def create_chat_tab(self):
        """创建聊天选项卡"""
        chat_widget = QWidget()
        layout = QVBoxLayout(chat_widget)
        
        # 聊天显示区域
        self.chat_display = QTextEdit()
        self.chat_display.setReadOnly(True)
        font = QFont("微软雅黑", 10)
        self.chat_display.setFont(font)
        # 启用HTML显示以支持markdown
        self.chat_display.setAcceptRichText(True)
        layout.addWidget(self.chat_display)
        
        # 输入区域
        input_layout = QHBoxLayout()
        
        self.message_input = QLineEdit()
        self.message_input.returnPressed.connect(self.send_message)
        input_layout.addWidget(self.message_input)
        
        self.send_button = QPushButton("发送")
        self.send_button.clicked.connect(self.send_message)
        input_layout.addWidget(self.send_button)
        
        layout.addLayout(input_layout)
        
        return chat_widget
        
    def create_server_tab(self):
        """创建服务器选项卡"""
        server_widget = QWidget()
        layout = QVBoxLayout(server_widget)
        
        # 服务器选择区域
        server_group = QGroupBox("服务器连接")
        server_layout = QVBoxLayout(server_group)
        
        # 服务器选择下拉框
        self.server_combo = QComboBox()
        server_layout.addWidget(QLabel("选择服务器:"))
        server_layout.addWidget(self.server_combo)
        
        # 连接按钮布局
        connect_layout = QHBoxLayout()
        self.connect_button = QPushButton("连接")
        self.connect_button.clicked.connect(self.connect_to_server)
        self.connect_all_button = QPushButton("连接所有")
        self.connect_all_button.clicked.connect(self.connect_to_all_servers)
        self.disconnect_button = QPushButton("断开连接")
        self.disconnect_button.clicked.connect(self.disconnect_from_server)
        self.disconnect_button.setEnabled(False)
        connect_layout.addWidget(self.connect_button)
        connect_layout.addWidget(self.connect_all_button)
        connect_layout.addWidget(self.disconnect_button)
        server_layout.addLayout(connect_layout)
        
        layout.addWidget(server_group)
        
        # 工具列表区域
        tools_group = QGroupBox("可用工具")
        tools_layout = QVBoxLayout(tools_group)
        
        self.tools_table = QTableWidget()
        self.tools_table.setColumnCount(3)
        self.tools_table.setHorizontalHeaderLabels(["工具名称", "服务器", "描述"])
        self.tools_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tools_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tools_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tools_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        tools_layout.addWidget(self.tools_table)
        
        layout.addWidget(tools_group)
        
        return server_widget
        
    def create_whitelist_tab(self):
        """创建白名单选项卡"""
        whitelist_widget = QWidget()
        layout = QVBoxLayout(whitelist_widget)
        
        # 白名单列表
        self.whitelist_table = QTableWidget()
        self.whitelist_table.setColumnCount(1)
        self.whitelist_table.setHorizontalHeaderLabels(["工具名称"])
        self.whitelist_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.whitelist_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.whitelist_table)
        
        # 操作按钮
        button_layout = QHBoxLayout()
        self.add_whitelist_button = QPushButton("添加到白名单")
        self.add_whitelist_button.clicked.connect(self.add_to_whitelist)
        self.remove_whitelist_button = QPushButton("从白名单移除")
        self.remove_whitelist_button.clicked.connect(self.remove_from_whitelist)
        self.refresh_whitelist_button = QPushButton("刷新白名单")
        self.refresh_whitelist_button.clicked.connect(self.refresh_whitelist)
        button_layout.addWidget(self.add_whitelist_button)
        button_layout.addWidget(self.remove_whitelist_button)
        button_layout.addWidget(self.refresh_whitelist_button)
        layout.addLayout(button_layout)
        
        return whitelist_widget
        
    def create_log_tab(self):
        """创建日志选项卡"""
        log_widget = QWidget()
        layout = QVBoxLayout(log_widget)
        
        self.log_display = QTextEdit()
        self.log_display.setReadOnly(True)
        font = QFont("微软雅黑", 9)
        self.log_display.setFont(font)
        layout.addWidget(self.log_display)
        
        # 清除日志按钮
        clear_log_button = QPushButton("清除日志")
        clear_log_button.clicked.connect(self.clear_log)
        layout.addWidget(clear_log_button)
        
        return log_widget
        
    def load_config(self):
        """加载配置"""
        try:
            config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_config.json")
            if os.path.exists(config_path):
                with open(config_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    servers = config.get("mcpServers", {})
                    self.server_combo.clear()
                    for name in servers.keys():
                        self.server_combo.addItem(name)
        except Exception as e:
            self.log_message(f"加载配置失败: {str(e)}", "ERROR")
            
    def auto_connect_all_servers(self):
        """自动连接所有服务器"""
        self.log_message("开始自动连接所有服务器...", "INFO")
        self.statusBar().showMessage("正在连接所有服务器...")
        try:
            future = self.worker.connect_to_server(connect_all=True)
            self.log_message("已调用连接所有服务器方法", "INFO")
        except Exception as e:
            self.log_message(f"调用连接所有服务器方法时出错: {str(e)}", "ERROR")
            self.statusBar().showMessage(f"连接调用失败: {str(e)}")
            
    def connect_to_server(self):
        """连接到选定的服务器"""
        server_name = self.server_combo.currentText()
        if server_name:
            self.statusBar().showMessage(f"正在连接服务器: {server_name}...")
            self.connect_button.setEnabled(False)
            self.connect_all_button.setEnabled(False)
            self.worker.connect_to_server(server_name=server_name)
            
    def connect_to_all_servers(self):
        """连接到所有服务器"""
        self.statusBar().showMessage("正在连接所有服务器...")
        self.connect_button.setEnabled(False)
        self.connect_all_button.setEnabled(False)
        self.worker.connect_to_server(connect_all=True)
            
    def disconnect_from_server(self):
        """断开服务器连接"""
        # 断开所有服务器连接
        async def run_async():
            try:
                await self.worker.client.cleanup()
                self.worker.client.sessions.clear()
                self.log_message.emit("已断开所有服务器连接", "INFO")
            except Exception as e:
                self.log_message.emit(f"断开连接时出错: {str(e)}", "ERROR")
        
        if self.worker.loop and self.worker.loop.is_running():
            asyncio.run_coroutine_threadsafe(run_async(), self.worker.loop)
        
        self.statusBar().showMessage("已断开连接")
        self.connect_button.setEnabled(True)
        self.connect_all_button.setEnabled(True)
        self.disconnect_button.setEnabled(False)
        # 清空工具列表
        self.tools_table.setRowCount(0)
        
    def send_message(self):
        """发送消息"""
        message = self.message_input.text().strip()
        if message:
            self.append_to_chat(f"你: {message}")
            self.message_input.clear()
            self.send_button.setEnabled(False)
            # 发送消息并等待响应
            future = self.worker.send_message(message)
            # 可以选择在这里等待响应，或者让异步操作自行完成
        else:
            self.statusBar().showMessage("请输入消息")
            
    def add_to_whitelist(self):
        """添加到白名单"""
        selected_rows = self.tools_table.selectionModel().selectedRows()
        if selected_rows:
            row = selected_rows[0].row()
            tool_name = self.tools_table.item(row, 0).text()
            self.worker.add_to_whitelist(tool_name)
            self.refresh_whitelist()
            self.statusBar().showMessage(f"已将 '{tool_name}' 添加到白名单")
        else:
            # 弹出输入框让用户输入工具名称
            tool_name, ok = QInputDialog.getText(self, "添加到白名单", "请输入工具名称:")
            if ok and tool_name:
                self.worker.add_to_whitelist(tool_name)
                self.refresh_whitelist()
                self.statusBar().showMessage(f"已将 '{tool_name}' 添加到白名单")
                
    def remove_from_whitelist(self):
        """从白名单移除"""
        selected_rows = self.whitelist_table.selectionModel().selectedRows()
        if selected_rows:
            row = selected_rows[0].row()
            tool_name = self.whitelist_table.item(row, 0).text()
            self.worker.remove_from_whitelist(tool_name)
            self.refresh_whitelist()
            self.statusBar().showMessage(f"已从白名单中移除 '{tool_name}'")
            
    def refresh_whitelist(self):
        """刷新白名单"""
        whitelist = self.worker.get_whitelist()
        self.whitelist_table.setRowCount(0)  # 清空现有内容
        for i, tool_name in enumerate(whitelist):
            self.whitelist_table.insertRow(i)
            item = QTableWidgetItem(tool_name)
            item.setToolTip(f"白名单工具: {tool_name}")
            self.whitelist_table.setItem(i, 0, item)
        
        # 如果白名单为空，显示提示信息
        if len(whitelist) == 0:
            self.whitelist_table.setRowCount(1)
            empty_item = QTableWidgetItem("白名单为空")
            empty_item.setFlags(empty_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            empty_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.whitelist_table.setItem(0, 0, empty_item)
            
    def clear_log(self):
        """清除日志"""
        self.log_display.clear()
        
    def append_to_chat(self, message: str):
        """添加消息到聊天显示区域"""
        # 在消息前添加一个空行以增加间距
        self.chat_display.insertHtml("<br>")
        # 简单的markdown到HTML转换
        formatted_message = self.markdown_to_html(message)
        self.chat_display.insertHtml(formatted_message + "<br>")
        # 自动滚动到底部
        cursor = self.chat_display.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.chat_display.setTextCursor(cursor)
        
    def markdown_to_html(self, text: str) -> str:
        """将markdown文本转换为HTML"""
        import re
        
        # 转换粗体 **text**
        text = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', text)
        
        # 转换斜体 *text*
        text = re.sub(r'\*(.*?)\*', r'<i>\1</i>', text)
        
        # 转换代码块 ```code```
        text = re.sub(r'```(.*?)```', r'<code>\1</code>', text, flags=re.DOTALL)
        
        # 转换行内代码 `code`
        text = re.sub(r'`(.*?)`', r'<code>\1</code>', text)
        
        # 转换标题 # Header
        text = re.sub(r'^# (.*?)$', r'<h1>\1</h1>', text, flags=re.MULTILINE)
        text = re.sub(r'^## (.*?)$', r'<h2>\1</h2>', text, flags=re.MULTILINE)
        text = re.sub(r'^### (.*?)$', r'<h3>\1</h3>', text, flags=re.MULTILINE)
        
        # 转换无序列表 - item
        lines = text.split('\n')
        in_list = False
        for i, line in enumerate(lines):
            if line.strip().startswith('- '):
                if not in_list:
                    lines[i] = '<ul><li>' + line[2:] + '</li>'
                    in_list = True
                else:
                    lines[i] = '<li>' + line[2:] + '</li>'
            else:
                if in_list:
                    lines[i-1] = lines[i-1] + '</ul>'
                    in_list = False
        if in_list:
            lines[-1] = lines[-1] + '</ul>'
        text = '\n'.join(lines)
        
        # 处理换行符
        text = text.replace('\n', '<br>')
        
        return text
        
    def log_message(self, message: str, level: str = "INFO"):
        """记录日志消息"""
        # 添加时间戳和日志级别
        from datetime import datetime
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        # 根据日志级别设置颜色
        color_map = {
            "INFO": "black",
            "WARNING": "orange",
            "ERROR": "red",
            "DEBUG": "gray"
        }
        color = color_map.get(level, "black")
        
        # 添加HTML格式的日志消息
        formatted_message = f'<span style="color: {color};">[{timestamp}] [{level}] {message}</span>'
        self.log_display.insertHtml(formatted_message + "<br>")
        # 自动滚动到底部
        self.log_display.moveCursor(QTextCursor.MoveOperation.End)
        
    # 信号处理函数
    def on_connected(self, message: str):
        """处理连接成功信号"""
        self.statusBar().showMessage(message)
        self.connect_button.setEnabled(True)
        self.connect_all_button.setEnabled(True)
        self.disconnect_button.setEnabled(True)
        self.log_message(f"连接成功: {message}", "INFO")
        
    def on_connection_failed(self, error: str):
        """处理连接失败信号"""
        self.statusBar().showMessage(f"连接失败: {error}")
        self.connect_button.setEnabled(True)
        self.connect_all_button.setEnabled(True)
        self.disconnect_button.setEnabled(False)
        QMessageBox.critical(self, "连接失败", f"无法连接到服务器: {error}")
        self.log_message(f"连接失败: {error}", "ERROR")
        
    def on_tool_list_updated(self, tool_list: list):
        """处理工具列表更新信号"""
        try:
            self.log_message(f"GUI接收到工具列表更新信号，工具数量: {len(tool_list)}", "INFO")
            
            # 清空现有内容
            self.tools_table.setRowCount(0)
            
            # 按服务器名称分组显示工具
            tool_groups = {}
            for tool_info in tool_list:
                server = tool_info.get("server", "Unknown")
                if server not in tool_groups:
                    tool_groups[server] = []
                tool_groups[server].append(tool_info)
            
            # 更新工具表格
            total_rows = 0
            for server, tools in tool_groups.items():
                # 为每个服务器添加一个标题行
                self.tools_table.insertRow(total_rows)
                server_item = QTableWidgetItem(f"=== {server} ===")
                server_item.setFlags(server_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                font = QFont()
                font.setBold(True)
                server_item.setFont(font)
                server_item.setBackground(QColor(240, 240, 240))
                self.tools_table.setItem(total_rows, 0, server_item)
                self.tools_table.setSpan(total_rows, 0, 1, 3)  # 合并三列
                total_rows += 1
                
                # 添加该服务器的工具
                for tool_info in tools:
                    self.tools_table.insertRow(total_rows)
                    # 工具名称
                    name_item = QTableWidgetItem(tool_info.get("name", ""))
                    name_item.setToolTip(f"工具名称: {tool_info.get('name', '')}")
                    self.tools_table.setItem(total_rows, 0, name_item)
                    
                    # 服务器
                    server_item = QTableWidgetItem(tool_info.get("server", ""))
                    server_item.setToolTip(f"服务器: {tool_info.get('server', '')}")
                    self.tools_table.setItem(total_rows, 1, server_item)
                    
                    # 描述
                    desc_item = QTableWidgetItem(tool_info.get("description", ""))
                    desc_item.setToolTip(f"描述: {tool_info.get('description', '')}")
                    self.tools_table.setItem(total_rows, 2, desc_item)
                    
                    total_rows += 1
            
            self.statusBar().showMessage(f"已加载 {len(tool_list)} 个工具")
            self.log_message(f"GUI工具列表更新完成，显示 {self.tools_table.rowCount()} 行", "INFO")
            
            # 如果工具列表为空，显示提示信息
            if len(tool_list) == 0:
                self.tools_table.setRowCount(1)
                empty_item = QTableWidgetItem("未加载到任何工具，请检查服务器连接")
                empty_item.setFlags(empty_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                empty_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tools_table.setItem(0, 0, empty_item)
                self.tools_table.setSpan(0, 0, 1, 3)
                self.statusBar().showMessage("未加载到任何工具，请检查服务器连接")
                self.log_message("工具列表为空", "WARNING")
            else:
                # 调整列宽
                self.tools_table.resizeColumnsToContents()
        except Exception as e:
            import traceback
            self.log_message(f"处理工具列表更新信号时出错: {str(e)}", "ERROR")
            self.log_message(f"详细错误信息: {traceback.format_exc()}", "DEBUG")
            self.statusBar().showMessage(f"处理工具列表更新失败: {str(e)}")
        
    def on_response_received(self, response: str):
        """处理收到响应信号"""
        self.append_to_chat(f"AI: {response}")
        self.send_button.setEnabled(True)
        
    def on_log_message(self, message: str, level: str = "INFO"):
        """处理日志消息信号"""
        self.log_message(message, level)
        
    def on_tool_confirmation_needed(self, tool_name: str, tool_args: dict):
        """处理需要工具确认信号"""
        # TODO: 实现工具确认对话框
        self.log_message(f"需要确认工具调用: {tool_name}，参数: {tool_args}", "INFO")
        pass
        
    def on_progress_update(self, message: str, percentage: int):
        """处理进度更新信号"""
        self.statusBar().showMessage(message)
        if percentage >= 0:
            self.progress_bar.setVisible(True)
            self.progress_bar.setValue(percentage)
            if percentage >= 100:
                # 延迟隐藏进度条
                QTimer.singleShot(1000, lambda: self.progress_bar.setVisible(False))
        else:
            self.progress_bar.setVisible(False)
        
    def closeEvent(self, event):
        """关闭事件"""
        # 停止工作线程
        self.worker.stop_loop()
        self.worker_thread.quit()
        self.worker_thread.wait()
        event.accept()


def main():
    """主函数"""
    app = QApplication(sys.argv)
    app.setApplicationName("MCP 客户端")
    
    # 设置应用程序样式
    app.setStyle("Fusion")
    
    # 创建主窗口
    window = MCPMainWindow()
    window.show()
    
    # 运行应用程序
    sys.exit(app.exec())


if __name__ == "__main__":
    main()