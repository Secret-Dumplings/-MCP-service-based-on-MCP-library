#!/usr/bin/env python3
"""
增强版MCP客户端
支持从mcp_config.json配置文件读取并连接到MCP服务器

运行示例：
    uv run enhanced_client.py                           # 使用配置文件中的所有MCP服务器
    uv run enhanced_client.py ./weather.py              # Python编写的MCP服务器
    uv run enhanced_client.py ./dist/index.js           # Node编写的MCP服务器
"""
import asyncio
import sys
import json
import os
from contextlib import AsyncExitStack
from typing import Optional, Dict, Any
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.sse import sse_client
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()  # 读取 .env 中的 API 密钥（如果有的话）

# 配置文件路径
CONFIG_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_config.json")


class EnhancedMCPClient:
    def __init__(self):
        self.sessions: Dict[str, ClientSession] = {}  # 存储多个服务器会话
        self.exit_stacks: Dict[str, AsyncExitStack] = {}  # 存储多个退出栈
        self.exit_stack = AsyncExitStack()  # 主退出栈
        # 直接写死ModelScope的API密钥
        self.client = OpenAI(
            api_key="your_modelscope_api_key",
            base_url="https://api-inference.modelscope.cn/v1"
        )
        self.mcp_servers = {}  # 存储从配置文件读取的MCP服务器信息

    # ------------- 配置管理 -------------
    def load_mcp_config(self) -> Dict[str, Any]:
        """
        从配置文件加载MCP服务器配置
        
        Returns:
            Dict[str, Any]: MCP服务器配置字典
        """
        try:
            if os.path.exists(CONFIG_FILE_PATH):
                with open(CONFIG_FILE_PATH, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    self.mcp_servers = config.get("mcpServers", {})
                    print(f"已加载MCP配置，发现 {len(self.mcp_servers)} 个服务器")
                    return self.mcp_servers
            else:
                print(f"配置文件 {CONFIG_FILE_PATH} 不存在")
                return {}
        except Exception as e:
            print(f"加载MCP配置失败: {e}")
            return {}

    # ------------- 服务器连接 -------------
    async def connect_to_server(self, server_script_path: str = None, server_name: str = None, connect_all: bool = False) -> None:
        """
        连接到MCP服务器
        
        Args:
            server_script_path (str, optional): 服务器脚本路径，如果提供则连接到本地脚本服务器
            server_name (str, optional): 配置文件中的服务器名称
            connect_all (bool, optional): 是否连接所有配置的服务器
        """
        if server_script_path:
            # 连接到本地脚本服务器
            await self._connect_to_local_server(server_script_path)
        elif server_name:
            # 连接到配置文件中指定名称的服务器
            await self._connect_to_named_server(server_name)
        elif connect_all:
            # 连接到所有配置的服务器
            await self._connect_to_all_configured_servers()
        else:
            # 从配置文件连接到MCP服务器（连接到第一个）
            await self._connect_to_configured_servers()

    async def _connect_to_local_server(self, server_script_path: str) -> None:
        """连接到本地脚本服务器"""
        # 定义服务器名称在最开始
        server_name = "local_server"
        
        is_python = server_script_path.endswith(".py")
        is_js = server_script_path.endswith(".js")
        if not (is_python or is_js):
            raise ValueError("服务器脚本必须是 .py 或 .js 文件")
        
        command = "python" if is_python else "node"
        # 为MCP服务器设置环境变量
        env = os.environ.copy()
        env["PYTHONPATH"] = os.path.dirname(server_script_path)
        
        server_params = StdioServerParameters(
            command=command,
            args=[server_script_path],
            env=env,
        )

        # 为本地服务器创建独立的退出栈
        exit_stack = AsyncExitStack()
        self.exit_stacks[server_name] = exit_stack
        
        stdio_transport = await exit_stack.enter_async_context(
            stdio_client(server_params)
        )
        stdio, write = stdio_transport
        session = await exit_stack.enter_async_context(
            ClientSession(stdio, write)
        )
        await session.initialize()
        
        # 为本地服务器存储独立的会话
        self.sessions[server_name] = session

        tools = (await session.list_tools()).tools
        print("已连接到本地服务器，工具列表：", [t.name for t in tools])

    async def _connect_to_named_server(self, server_name: str) -> None:
        """连接到配置文件中指定名称的服务器"""
        if not self.mcp_servers:
            self.load_mcp_config()
            
        if server_name not in self.mcp_servers:
            raise ValueError(f"未找到名为 '{server_name}' 的MCP服务器")
            
        server_config = self.mcp_servers[server_name]
        server_type = server_config.get("type", "stdio")
        
        if server_type == "stdio":
            await self._connect_stdio_server(server_config, server_name)
        elif server_type == "sse":
            await self._connect_sse_server(server_config, server_name)
        else:
            raise ValueError(f"不支持的服务器类型: {server_type}")

    async def _connect_stdio_server(self, server_config: Dict[str, Any], server_name: str) -> None:
        """连接到stdio类型的服务器"""
        command = server_config.get("command", "mcp-server")
        args = server_config.get("args", [])
        
        server_params = StdioServerParameters(
            command=command,
            args=args,
        )

        # 为每个服务器创建独立的退出栈
        exit_stack = AsyncExitStack()
        self.exit_stacks[server_name] = exit_stack
        
        try:
            stdio_transport = await exit_stack.enter_async_context(
                stdio_client(server_params)
            )
            stdio, write = stdio_transport
            session = await exit_stack.enter_async_context(
                ClientSession(stdio, write)
            )
            await session.initialize()
            
            # 为每个服务器存储独立的会话
            self.sessions[server_name] = session

            tools = (await session.list_tools()).tools
            print(f"已连接到stdio服务器 '{server_name}'，工具列表：", [t.name for t in tools])
        except Exception as e:
            print(f"连接到stdio服务器 '{server_name}' 失败: {e}")
            # 清理退出栈
            try:
                await exit_stack.aclose()
            except:
                pass
            # 从退出栈字典中移除
            if server_name in self.exit_stacks:
                del self.exit_stacks[server_name]
            raise

    async def _connect_sse_server(self, server_config: Dict[str, Any], server_name: str) -> None:
        """连接到sse类型的服务器"""
        url = server_config.get("url")
        if not url:
            raise ValueError(f"SSE服务器 '{server_name}' 缺少URL配置")
            
        print(f"正在连接到SSE服务器 '{server_name}' ({url})...")
        # 注意：SSE连接的实现可能需要额外的依赖和配置
        # 这里提供一个基本框架
        # 为每个服务器创建独立的退出栈
        exit_stack = AsyncExitStack()
        self.exit_stacks[server_name] = exit_stack
        
        try:
            sse_transport = await exit_stack.enter_async_context(
                sse_client(url)
            )
            stdio, write = sse_transport
            session = await exit_stack.enter_async_context(
                ClientSession(stdio, write)
            )
            await session.initialize()
            
            # 为每个服务器存储独立的会话
            self.sessions[server_name] = session

            tools = (await session.list_tools()).tools
            print(f"已连接到SSE服务器 '{server_name}'，工具列表：", [t.name for t in tools])
        except Exception as e:
            print(f"连接到SSE服务器 '{server_name}' 失败: {e}")
            # 清理退出栈
            try:
                await exit_stack.aclose()
            except:
                pass
            # 从退出栈字典中移除
            if server_name in self.exit_stacks:
                del self.exit_stacks[server_name]
            raise

    async def _connect_to_configured_servers(self) -> None:
        """连接到配置文件中的MCP服务器（第一个）"""
        if not self.mcp_servers:
            self.load_mcp_config()
            
        if not self.mcp_servers:
            print("没有配置的MCP服务器")
            return

        print("可用的MCP服务器:")
        for name, config in self.mcp_servers.items():
            print(f"  - {name}: {config.get('type', 'unknown')} ({config.get('url', config.get('command', 'no details'))})")

        # 连接到第一个配置的服务器
        server_name = list(self.mcp_servers.keys())[0]
        print(f"\n连接到MCP服务器: {server_name}")
        await self._connect_to_named_server(server_name)
        
    async def _connect_to_all_configured_servers(self) -> None:
        """连接到配置文件中的所有MCP服务器"""
        if not self.mcp_servers:
            self.load_mcp_config()
            
        if not self.mcp_servers:
            print("没有配置的MCP服务器")
            return
            
        print("正在连接所有MCP服务器...")
        connected_servers = []
        
        # 依次连接所有配置的服务器
        for server_name, server_config in self.mcp_servers.items():
            try:
                print(f"正在连接到服务器: {server_name}")
                await self._connect_to_named_server(server_name)
                connected_servers.append(server_name)
                print(f"成功连接到服务器: {server_name}")
            except Exception as e:
                print(f"连接服务器 {server_name} 失败: {e}")
                
        print(f"已完成连接，成功连接 {len(connected_servers)} 个服务器: {connected_servers}")

    # ------------- 工具调用确认 -------------
    def confirm_tool_call(self, tool_name: str, tool_args: dict) -> tuple[bool, str]:
        """
        确认工具调用，用户可以选择接受或拒绝
        
        Args:
            tool_name (str): 工具名称
            tool_args (dict): 工具参数
            
        Returns:
            tuple[bool, str]: (是否接受, 拒绝原因)
        """
        print(f"\n{'='*50}")
        print(f"即将调用工具: {tool_name}")
        print(f"参数: {tool_args}")
        print(f"{'='*50}")
        
        while True:
            choice = input("是否执行此工具调用? (y/n): ").strip().lower()
            if choice in ['y', 'yes', '是', '']:
                return True, ""
            elif choice in ['n', 'no', '否']:
                reason = input("请输入拒绝原因: ").strip()
                return False, reason
            else:
                print("请输入 'y' 表示接受，'n' 表示拒绝")

    # ------------- 查询处理 -------------
    async def process_query(self, query: str) -> str:
        if not self.sessions:
            return "错误：未连接到任何服务器"
            
        try:
            messages = [{"role": "user", "content": query}]

            # 收集所有服务器的工具
            available_tools = []
            for server_name, session in self.sessions.items():
                try:
                    tools = (await session.list_tools()).tools
                    for t in tools:
                        # 为工具名称添加服务器前缀以区分不同服务器的同名工具
                        tool_name = f"{server_name}__{t.name}" if len(self.sessions) > 1 else t.name
                        available_tools.append({
                            "name": tool_name,
                            "description": t.description,
                            "inputSchema": t.inputSchema,
                            "server_name": server_name,  # 记录工具所属的服务器
                            "original_name": t.name  # 记录原始工具名称
                        })
                except Exception as e:
                    print(f"从服务器 {server_name} 获取工具列表时出错: {e}")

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

            response = self.client.chat.completions.create(
                model="Qwen/Qwen3-235B-A22B-Instruct-2507",
                max_tokens=1000,
                messages=messages,
                tools=openai_tools if openai_tools else None,
            )

            final_text = []

            while True:
                choice = response.choices[0]
                message = choice.message
                
                # 添加文本响应
                if message.content:
                    final_text.append(message.content)

                # 处理工具调用
                if message.tool_calls:
                    for tool_call in message.tool_calls:
                        tool_name = tool_call.function.name
                        try:
                            tool_args = json.loads(tool_call.function.arguments)
                        except json.JSONDecodeError:
                            tool_args = {}

                        try:
                            # 查找对应的工具信息
                            tool_info = next((t for t in available_tools if t["name"] == tool_name), None)
                            if not tool_info:
                                raise ValueError(f"未找到工具: {tool_name}")
                            
                            # 获取对应的服务器会话
                            server_name = tool_info["server_name"]
                            session = self.sessions[server_name]
                            original_tool_name = tool_info["original_name"]
                            
                            # 请求用户确认工具调用
                            accepted, reject_reason = self.confirm_tool_call(tool_name, tool_args)
                            
                            if accepted:
                                result = await session.call_tool(original_tool_name, tool_args)
                                
                                # 添加助手消息
                                messages.append({"role": "assistant", "content": message.content or "", "tool_calls": [tool_call]})
                                
                                # 添加工具结果
                                # Extract text content from MCP result
                                tool_content = ""
                                if hasattr(result, 'content') and result.content:
                                    if isinstance(result.content, list):
                                        # Handle list of content blocks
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
                                    # 如果没有content或structuredContent，尝试直接转换为字符串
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

                    # 再次请求模型
                    response = self.client.chat.completions.create(
                        model="Qwen/Qwen3-235B-A22B-Instruct-2507",
                        max_tokens=1000,
                        messages=messages,
                        tools=openai_tools if openai_tools else None,
                    )
                    
                    # 添加新一轮响应
                    if response.choices[0].message.content:
                        final_text.append(response.choices[0].message.content)
                else:
                    # 没有 tool_use，结束循环
                    break

            return "\n".join(final_text)
        except Exception as e:
            return f"处理查询时出错: {str(e)}"

    # ------------- 交互式聊天 -------------
    async def chat_loop(self) -> None:
        print("\nMCP 客户端已启动！输入你的查询，输入 quit 退出。")
        while True:
            try:
                query = input("\n你: ").strip()
                if query.lower() == "quit":
                    break
                response = await self.process_query(query)
                print("\n" + response)
            except Exception as e:
                print(f"错误: {e}")

    # ------------- 资源清理 -------------
    async def cleanup(self) -> None:
        # 清理所有服务器的退出栈
        for server_name, exit_stack in self.exit_stacks.items():
            try:
                await exit_stack.aclose()
                print(f"已清理服务器 {server_name} 的资源")
            except Exception as e:
                print(f"清理服务器 {server_name} 的资源时出错: {e}")
        
        # 清理主退出栈
        try:
            await self.exit_stack.aclose()
            print("已清理主资源")
        except Exception as e:
            print(f"清理主资源时出错: {e}")


# ------------- 主入口 -------------
async def main():
    if len(sys.argv) > 2:
        print("用法: python enhanced_client.py [server_name|path_to_server_script]")
        sys.exit(1)
        
    client = EnhancedMCPClient()
    
    # 加载MCP配置
    client.load_mcp_config()
    
    try:
        if len(sys.argv) == 2:
            arg = sys.argv[1]
            # 判断是服务器名称还是脚本路径
            if arg.endswith((".py", ".js")):
                # 连接到指定的本地脚本服务器
                await client.connect_to_server(server_script_path=arg)
            else:
                # 连接到配置文件中指定名称的服务器
                await client.connect_to_server(server_name=arg)
        else:
            # 连接到配置文件中的MCP服务器
            await client.connect_to_server()
        
        await client.chat_loop()
    finally:
        await client.cleanup()


if __name__ == "__main__":
    asyncio.run(main())