"""The `grokmap-mcp` command: start the MCP server, or say in one line how to get it.

The base `grokmap` package has no dependencies, so the MCP SDK may not be installed. This shim keeps
that case to one clear line instead of an ImportError traceback.
"""

from __future__ import annotations

import sys


def main() -> None:
    try:
        from grokmap.mcp_server import main as serve
    except ImportError:
        if any(a in ("--version", "-V") for a in sys.argv[1:]):
            from grokmap import __version__

            print(f"grokmap-mcp {__version__} (the MCP SDK is not installed)")
            return
        print(
            'grokmap-mcp needs the MCP SDK: pip install "grokmap[mcp]", or run it with uvx grokmap-mcp',
            file=sys.stderr,
        )
        raise SystemExit(2) from None
    serve()


if __name__ == "__main__":
    main()
