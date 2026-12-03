"""One disposable Python bot server, binding port zero without a port-selection race."""
import argparse
import asyncio
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app/src/main/python'))
from agents.guide_catalog import create_agent
from client_server.game_agent_server import GameServerAgent
from websockets import serve


async def run(args):
    server = GameServerAgent(host='127.0.0.1', port=0)
    server.agent_class = lambda: create_agent(args.agent)
    async with serve(server.handler, '127.0.0.1', 0) as socket:
        temporary = args.ready.with_suffix('.tmp')
        temporary.write_text(json.dumps({'port': socket.sockets[0].getsockname()[1]}))
        temporary.replace(args.ready)
        await asyncio.Future()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('agent')
    parser.add_argument('ready', type=Path)
    asyncio.run(run(parser.parse_args()))
