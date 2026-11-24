"""Run a guide bot through the existing websocket protocol, or list selectable IDs."""
import argparse
import asyncio
from agents.guide_catalog import agent_ids, create_agent
from client_server.game_agent_server import GameServerAgent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('agent', nargs='?', choices=agent_ids())
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    if args.list:
        print('\n'.join(agent_ids()))
        return
    if not args.agent:
        parser.error('select an agent, or use --list')
    # GameServerAgent creates a new no-argument class instance for each RPC init.
    selected_id = args.agent
    class SelectedAgent:
        def __new__(cls):
            return create_agent(selected_id)
    server = GameServerAgent(host=args.host, port=args.port)
    server.agent_class = SelectedAgent
    asyncio.run(server.start())


if __name__ == '__main__':
    main()
