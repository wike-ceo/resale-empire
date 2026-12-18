import os

import uvicorn

if __name__ == "__main__":
    os.umask(0o077)
    uvicorn.run(
        "empire.web:create_app",
        factory=True,
        host="127.0.0.1",
        port=3000,
        access_log=False,
        proxy_headers=False,
    )
