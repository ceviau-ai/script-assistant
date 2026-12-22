"""Start the app: python3 -m script_assistant"""

import sys

from .config import ConfigError, load_config
from .server import create_server


def main():
    try:
        config = load_config()
    except ConfigError as error:
        sys.exit(f"Config error: {error}")

    try:
        server = create_server(config)
    except OSError as error:
        sys.exit(f"Cannot start on {config.host}:{config.port}: {error}")

    print(f"Script Assistant: http://{config.host}:{config.port} (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
