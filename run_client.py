import asyncio
from mcp_client import MCPOrchestrator
from prompts import FILESYSTEM_SERVER_PROMPT


async def main():

    agent = MCPOrchestrator(
        system_prompt=FILESYSTEM_SERVER_PROMPT
    )

    await agent.connect()

    while True:

        user_input = input("\n> ")

        if user_input.lower() in ["exit", "quit"]:
            break

        response = await agent.ask(user_input)

        print("\n", response)


if __name__ == "__main__":
    asyncio.run(main())
