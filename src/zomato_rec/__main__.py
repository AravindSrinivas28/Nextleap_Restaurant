from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

from zomato_rec import __version__
from zomato_rec.config_loader import (
    ensure_llm_configured_for_runtime,
    load_app_settings,
    redacted_settings_dict,
    resolve_path_under_root,
)
from zomato_rec.logging_config import setup_logging
from zomato_rec.paths import find_project_root

logger = logging.getLogger(__name__)


def _load_dotenv_from_project() -> Path:
    root = find_project_root()
    env_path = root / ".env"
    if env_path.is_file():
        load_dotenv(env_path)
    else:
        load_dotenv()
    return root


def cmd_health() -> int:
    settings = load_app_settings()
    pq = resolve_path_under_root(settings.paths.processed_parquet_path)
    logger.info("Health OK; processed dataset path resolved to %s", pq)
    print("ok")
    return 0


def cmd_config(args: argparse.Namespace) -> int:
    settings = load_app_settings()
    if args.strict:
        try:
            ensure_llm_configured_for_runtime(settings)
        except RuntimeError as e:
            logger.error("%s", e)
            print(e, file=sys.stderr)
            return 1
    print(json.dumps(redacted_settings_dict(settings), indent=2))
    return 0


def cmd_verify(_args: argparse.Namespace) -> int:
    """Validate config and require LLM credentials (stricter startup check)."""
    settings = load_app_settings()
    try:
        ensure_llm_configured_for_runtime(settings)
    except RuntimeError as e:
        logger.error("%s", e)
        print(e, file=sys.stderr)
        return 1
    print("verify ok: LLM API key is set")
    return 0


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    _load_dotenv_from_project()

    parser = argparse.ArgumentParser(prog="zomato-rec", description="Restaurant recommendation CLI")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_health = sub.add_parser("health", help="Load config and exit 0 if valid")
    p_health.set_defaults(handler=lambda _: cmd_health())

    p_cfg = sub.add_parser("config", help="Print redacted settings as JSON")
    p_cfg.add_argument(
        "--strict",
        action="store_true",
        help="Require GROQ_API_KEY (or LLM_API_KEY / OPENAI_API_KEY alias) to be set",
    )
    p_cfg.set_defaults(handler=cmd_config)

    p_verify = sub.add_parser("verify", help="Fail if LLM API key is missing")
    p_verify.set_defaults(handler=cmd_verify)

    args = parser.parse_args(argv)
    if args.command is None:
        return cmd_health()
    return int(args.handler(args))


if __name__ == "__main__":
    raise SystemExit(main())
