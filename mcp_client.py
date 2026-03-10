import asyncio
import os
from typing import Optional, List, Dict, Any

import ollama
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


OLLAMA_MODEL = "qwen2.5:7b"

FILESYSTEM_ROOT = r"C:\Users\Parshva Gang\Desktop\Vendor_Data"


class MCPOrchestrator:

    def __init__(self, system_prompt: str):

        self.session: Optional[ClientSession] = None
        self.tools: List[Dict[str, Any]] = []

        self.messages = [
            {"role": "system", "content": system_prompt}
        ]

        self._stdio_ctx = None
        self._session_ctx = None

    def sanitize_path(self, path: str) -> str:
        """
        Convert hallucinated absolute paths → relative paths
        """

        root = FILESYSTEM_ROOT.replace("\\", "/")
        path = path.replace("\\", "/")

        if root in path:
            path = path.replace(root, "")

        return path.lstrip("/")

    async def connect(self):

        server_params = StdioServerParameters(
            command="npx",
            args=[
                "-y",
                "@modelcontextprotocol/server-filesystem",
                FILESYSTEM_ROOT,
            ],
            env=os.environ.copy(),
            cwd=FILESYSTEM_ROOT,
        )

        self._stdio_ctx = stdio_client(server_params)
        read, write = await self._stdio_ctx.__aenter__()

        self._session_ctx = ClientSession(read, write)
        self.session = await self._session_ctx.__aenter__()

        await self.session.initialize()

        mcp_tools = await self.session.list_tools()

        self.tools = [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.inputSchema,
                },
            }
            for tool in mcp_tools.tools
        ]

        print("\nConnected MCP Tools:")
        print([tool["function"]["name"] for tool in self.tools])

    async def close(self):

        if self._session_ctx:
            await self._session_ctx.__aexit__(None, None, None)

        if self._stdio_ctx:
            await self._stdio_ctx.__aexit__(None, None, None)

    async def execute_tool(self, tool_name: str, tool_args: Dict):

        if "path" in tool_args:
            tool_args["path"] = self.sanitize_path(tool_args["path"])

        try:
            result = await self.session.call_tool(tool_name, tool_args)
            return result.content[0].text

        except Exception as e:
            return f"Tool error: {str(e)}"

    async def ask(self, user_input: str, max_steps: int = 20):

        self.messages = [
            self.messages[0],
            {"role": "user", "content": user_input},
        ]

        for step in range(max_steps):

            response = ollama.chat(
                model=OLLAMA_MODEL,
                messages=self.messages,
                tools=self.tools,
                options={
                    "temperature": 0,
                    "num_ctx": 8192,
                },
            )

            msg = response.message

            if not msg.tool_calls:

                return msg.content

            self.messages.append(
                {
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": msg.tool_calls,
                }
            )

            for call in msg.tool_calls:

                tool_name = call.function.name
                tool_args = call.function.arguments
                print("\n----------------------------------------\n")
                print(f"\nStep {step}")
                print(f"Tool → {tool_name}")
                print(f"Args → {tool_args}")

                tool_output = await self.execute_tool(tool_name, tool_args)

                print("Result: \n")
                print(tool_output[:50])
                print("\n----------------------------------------\n")

                # Auto-recovery if path fails
                if "does not exist" in tool_output.lower():

                    print("\nRetrying via directory discovery...")

                    root_listing = await self.execute_tool(
                        "list_directory",
                        {"path": ""}
                    )

                    self.messages.append(
                        {
                            "role": "tool",
                            "name": "list_directory",
                            "content": root_listing,
                        }
                    )

                self.messages.append(
                    {
                        "role": "tool",
                        "name": tool_name,
                        "content": f"Tool result:\n{tool_output}\n\nContinue solving the task."
                    }
                )

        return "Agent stopped: too many reasoning steps."