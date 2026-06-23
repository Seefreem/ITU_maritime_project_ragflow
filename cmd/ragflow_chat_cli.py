#!/usr/bin/env python3
#
#  Copyright 2026 The InfiniFlow Authors. All Rights Reserved.
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
#

"""Interactive RAGFlow chat debugger.

The tool calls RAGFlow's chat completion endpoint with ``debug_pipeline`` enabled
and renders each major RAG step for one chat turn.
"""

import argparse
import json
import os
import sys
import textwrap
import urllib.error
import urllib.request

DEFAULT_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "ragflow_chat_cli_config.json")


def parse_args():
    parser = argparse.ArgumentParser(description="Interact with a RAGFlow Chat assistant and print RAG pipeline debug data.")
    parser.add_argument("--config", default=os.getenv("RAGFLOW_CHAT_CLI_CONFIG", DEFAULT_CONFIG_PATH), help="JSON config file path.")
    parser.add_argument("--base-url", help="RAGFlow server URL.")
    parser.add_argument("--api-key", help="RAGFlow API key.")
    parser.add_argument("--chat-id", help="Chat assistant ID.")
    parser.add_argument("--session-id", help="Existing chat session ID.")
    parser.add_argument("--question", help="Run one question and exit.")
    parser.add_argument("--timeout", type=int, help="HTTP timeout in seconds.")
    args = parser.parse_args()
    config = load_config(args.config)
    apply_config(args, config)
    return args


def load_config(path):
    if not path or not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def config_value(args, config, name, env_name, default=None):
    value = getattr(args, name, None)
    if value is not None:
        return value
    if env_name in os.environ:
        return os.environ[env_name]
    return config.get(name, default)


def apply_config(args, config):
    args.base_url = config_value(args, config, "base_url", "RAGFLOW_BASE_URL", "http://127.0.0.1:9380")
    args.api_key = config_value(args, config, "api_key", "RAGFLOW_API_KEY")
    args.chat_id = config_value(args, config, "chat_id", "RAGFLOW_CHAT_ID")
    args.session_id = config_value(args, config, "session_id", "RAGFLOW_SESSION_ID")
    args.timeout = int(config_value(args, config, "timeout", "RAGFLOW_TIMEOUT", 300))
    args.user_id = config_value(args, config, "user_id", "RAGFLOW_USER_ID", "")
    args.reference_metadata = config.get("reference_metadata", {"include": True})
    args.extra_payload = config.get("extra_payload", {})


def completion_url(base_url):
    base = base_url.rstrip("/")
    if base.endswith("/api/v1"):
        return f"{base}/chat/completions"
    return f"{base}/api/v1/chat/completions"


def post_json(url, api_key, payload, timeout):
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Connection failed: {exc.reason}") from exc


def render_value(value, width=100):
    if value is None or value == "":
        return "(empty)"
    if isinstance(value, (dict, list)):
        return json.dumps(value, indent=2, ensure_ascii=False)
    return "\n".join(textwrap.wrap(str(value), width=width, replace_whitespace=False, drop_whitespace=False))


def section(title, value):
    line = "=" * min(100, max(28, len(title) + 8))
    print(f"\n{line}\n{title}\n{line}")
    print(render_value(value))


def print_turn(question, data):
    debug = data.get("debug_pipeline") or {}
    section("User Input", debug.get("user_input", question))

    rewrite = debug.get("prompt_rewriting") or {}
    if rewrite.get("skipped"):
        section("Prompt Rewriting LLM Input", "Skipped: no multi-turn rewrite was needed.")
        section("Prompt Rewriting LLM Output", "Skipped.")
    else:
        section("Prompt Rewriting LLM Input", rewrite.get("input"))
        section("Prompt Rewriting LLM Output", rewrite.get("output"))

    section("Query For RAG", debug.get("rag_query"))
    section("Retrieved Document Metadata", debug.get("retrieved_documents"))
    section("Text Generation LLM Input", debug.get("generation_input") or data.get("prompt"))
    section("Generated Text", debug.get("generation_output") or data.get("answer"))

    if data.get("session_id"):
        print(f"\nSession ID: {data['session_id']}")


def ask(url, args, question):
    payload = {
        "chat_id": args.chat_id,
        "session_id": args.session_id,
        "question": question,
        "stream": False,
        "debug_pipeline": True,
        "reference_metadata": args.reference_metadata,
    }
    if args.user_id:
        payload["user_id"] = args.user_id
    payload.update(args.extra_payload)
    response = post_json(url, args.api_key, payload, args.timeout)
    if response.get("code") != 0:
        raise RuntimeError(response.get("message") or response)
    data = response.get("data") or {}
    if data.get("session_id"):
        args.session_id = data["session_id"]
    print_turn(question, data)


def missing_secret(value):
    return not value or str(value).startswith("replace-with-")


def main():
    args = parse_args()
    if missing_secret(args.api_key):
        raise SystemExit(f"Missing API key. Fill {args.config}, pass --api-key, or set RAGFLOW_API_KEY.")
    if missing_secret(args.chat_id):
        raise SystemExit(f"Missing chat assistant ID. Fill {args.config}, pass --chat-id, or set RAGFLOW_CHAT_ID.")

    url = completion_url(args.base_url)
    print(f"RAGFlow Chat CLI connected to {url}")
    print("Type a question, or /exit to quit.")

    if args.question:
        try:
            ask(url, args, args.question)
        except Exception as exc:  # noqa: BLE001 - keep one-shot failures readable.
            raise SystemExit(f"ERROR: {exc}") from exc
        return

    while True:
        try:
            question = input("\nYou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not question:
            continue
        if question in {"/exit", "/quit", "exit", "quit"}:
            return
        try:
            ask(url, args, question)
        except Exception as exc:  # noqa: BLE001 - CLI should show request failures plainly.
            print(f"\nERROR: {exc}", file=sys.stderr)


if __name__ == "__main__":
    main()
