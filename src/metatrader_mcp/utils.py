import os
from typing import Any, Optional, Union
from metatrader_client import client


def resolve_transport_config(transport=None, host=None, port=None):
	"""Resolve transport config: CLI flag > env var > default."""
	transport = transport or os.getenv("MCP_TRANSPORT", "sse")
	host = host or os.getenv("MCP_HOST", "0.0.0.0")
	port = port if port is not None else int(os.getenv("MCP_PORT", "8080"))
	return transport, host, port


def run_mcp(mcp, transport, host, port):
	"""Run the MCP server with the resolved transport config."""
	if transport == "stdio":
		mcp.run(transport="stdio")
	else:
		mcp.settings.host = host
		mcp.settings.port = port
		# Disable DNS rebinding protection when binding to all interfaces,
		# since the server is intended to be accessed remotely.
		if host == "0.0.0.0":
			mcp.settings.transport_security.enable_dns_rebinding_protection = False
		mcp.run(transport=transport)

def init(
	login: Optional[Union[str, int]],
	password: Optional[str],
	server: Optional[str],
	path: Optional[str] = None,
) -> Optional[client.MT5Client]:
	"""
	Initialize MT5Client

	Args:
		login (Optional[Union[str, int]]): Login ID
		password (Optional[str]): Password
		server (Optional[str]): Server name
		path (Optional[str]): Path to MT5 terminal executable (default: None for auto-detect)

	Returns:
		Optional[client.MT5Client]: MT5Client instance if all parameters are provided, None otherwise
	"""

	if login and password and server:
		trade_safety = {
			"dry_run": os.getenv("MT5_DRY_RUN", "").strip().lower() in {"1", "true", "yes", "on"},
		}

		for key, env_name in {
			"max_volume": "MT5_MAX_VOLUME",
			"min_sl_tp_distance_points": "MT5_MIN_SL_TP_DISTANCE_POINTS",
		}.items():
			value = os.getenv(env_name)
			if value not in (None, ""):
				trade_safety[key] = float(value)

		require_sl_tp = os.getenv("MT5_REQUIRE_SL_TP")
		if require_sl_tp is not None:
			trade_safety["require_sl_tp"] = require_sl_tp.strip().lower() in {"1", "true", "yes", "on"}

		config = {
			"login": int(login),
			"password": password,
			"server": server,
			"trade_safety": trade_safety,
		}

		# Add path to config if provided
		if path:
			config["path"] = path

		mt5_client = client.MT5Client(config=config)
		mt5_client.connect()
		return mt5_client

	return None
	
def get_client(ctx: Any) -> Optional[client.MT5Client]:
	return ctx.request_context.lifespan_context.client
