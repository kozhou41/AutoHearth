"""Compatibility shim — canonical module lives in `hshelm_operator.mcp.hsctl_mcp`."""
import _srcpath  # noqa: F401
import sys as _sys
import hshelm_operator.mcp.hsctl_mcp as _target

if __name__ == "__main__":
    raise SystemExit(_target.server.run())

_sys.modules[__name__] = _target
