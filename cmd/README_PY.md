# Load service from source code
Replace "gitee" as "github" before:
```bash
uv run python3 ragflow_deps/download_deps.py
```

```bash
pip install quart-auth
pip install peewee
pip install xxhash
pip install ruamel.yaml


```

```bash
conda activate maritime
```

```bash
source .venv/bin/activate
export PYTHONPATH=$(pwd)
bash docker/launch_backend_service.sh
```

In a new terminal:
```bash
cd web

source "$HOME/.nvm/nvm.sh"
nvm use 22.23.0
CHOKIDAR_USEPOLLING=true CHOKIDAR_INTERVAL=1000 npm run dev
```

Stop RAGFlow front-end and back-end service after development is complete:

pkill -f "ragflow_server.py|task_executor.py"

# Interact with RAGFlow via CLI
First of all, you need to configure the chat via:
    cmd/ragflow_chat_cli_config.json

```bash
python -m py_compile cmd/ragflow_chat_cli.py
```
