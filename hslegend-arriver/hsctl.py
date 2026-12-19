"""Compatibility shim — canonical module lives in `hshelm_operator.hsctl_cli`."""
import _srcpath  # noqa: F401
import sys as _sys
import hshelm_operator.hsctl_cli as _target

if __name__ == "__main__":
    raise SystemExit(_target.main())

_sys.modules[__name__] = _target
