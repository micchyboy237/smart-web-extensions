import argparse

import uvicorn

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Run the FastAPI server with custom host and port."
    )
    parser.add_argument(
        "--host", type=str, default="0.0.0.0", help="Host to run the server on"
    )
    parser.add_argument(
        "--port", type=int, default=8000, help="Port to run the server on"
    )
    args = parser.parse_args()

    # Point to the app variable inside app/server.py
    uvicorn.run(
        "app.server:app",
        host=args.host,
        port=args.port,
        reload=True,
        reload_dirs=["app"],
    )
