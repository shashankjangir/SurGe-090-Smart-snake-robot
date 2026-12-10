"""Gen 3 primary entry point: commissioning, hardware gait runs, dashboard, and controller.
"""
import os
import sys
from pathlib import Path

# Add directory and backend to path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

import test_3d_snake as runner


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "controller":
        import controller_node
        sys.argv.pop(1)
        return controller_node.main()
    if len(sys.argv) > 1 and sys.argv[1] == "dashboard":
        import atexit
        from web_dashboard.web_app import create_app
        sys.argv.pop(1)
        # CR-08: Default to secure loopback interface; explicitly require configuration for remote exposure
        host = os.environ.get("SURGE_HOST", "127.0.0.1")
        port = int(os.environ.get("SURGE_PORT", "5000"))
        if len(sys.argv) > 1 and sys.argv[1].startswith("--host="):
            host = sys.argv.pop(1).split("=", 1)[1]
        elif len(sys.argv) > 2 and sys.argv[1] == "--host":
            sys.argv.pop(1)
            host = sys.argv.pop(1)
        app = create_app()
        app.config["LAN_BOUND"] = host not in ("127.0.0.1", "localhost", "::1")
        runtime = app.config["CONTROL"]
        runtime.start_worker()
        atexit.register(runtime.close)
        atexit.register(app.config["GEN3"].close)
        try:
            app.run(host=host, port=port, debug=False, threaded=True)
        finally:
            app.config["GEN3"].close()
            runtime.close()
        return 0
    return runner.main()


if __name__ == "__main__":
    sys.exit(main())
