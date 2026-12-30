from __future__ import annotations

import os
import secrets
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from fastapi import status

AuthMode = Literal["optional", "required"]


class CaseApiAuthError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


@dataclass(frozen=True, slots=True)
class TokenBinding:
    token: str
    analyst_id: str | None = None


@dataclass(frozen=True, slots=True)
class AuthPrincipal:
    authenticated: bool
    required: bool = False
    reviewer: bool = False
    analyst_id: str | None = None


def _parse_single_token(raw: str) -> TokenBinding:
    if ":" in raw:
        analyst_id, secret = raw.split(":", 1)
        aid = analyst_id.strip()
        tok = secret.strip()
        if not aid or not tok:
            raise ValueError("CASE_API_TOKEN '<analyst_id>:<token>' requires non-empty values")
        return TokenBinding(token=tok, analyst_id=aid)
    return TokenBinding(token=raw, analyst_id=None)


def _parse_bound_pair(raw: str) -> TokenBinding:
    if ":" not in raw:
        raise ValueError("CASE_API_TOKENS entries must have '<analyst_id>:<token>' format")
    analyst_id, secret = raw.split(":", 1)
    aid = analyst_id.strip()
    tok = secret.strip()
    if not aid or not tok:
        raise ValueError("CASE_API_TOKENS '<analyst_id>:<token>' requires non-empty values")
    return TokenBinding(token=tok, analyst_id=aid)


@dataclass(frozen=True, slots=True)
class AuthConfig:
    mode: AuthMode
    bindings: tuple[TokenBinding, ...]
    reviewers: frozenset[str] = frozenset()

    @classmethod
    def from_sources(
        cls,
        *,
        token: str | None = None,
        tokens: str | None = None,
        mode: str | None = None,
    ) -> AuthConfig:
        raw_single = (token if token is not None else os.getenv("CASE_API_TOKEN") or "").strip()
        raw_multi = (tokens if tokens is not None else os.getenv("CASE_API_TOKENS") or "").strip()
        raw_mode = (mode if mode is not None else os.getenv("CASE_API_AUTH_MODE") or "").strip()

        bindings: list[TokenBinding] = []
        if raw_single:
            bindings.append(_parse_single_token(raw_single))
        if raw_multi:
            for item in raw_multi.split(","):
                stripped = item.strip()
                if stripped:
                    bindings.append(_parse_bound_pair(stripped))

        if raw_mode:
            lowered = raw_mode.lower()
            if lowered == "optional":
                resolved_mode: AuthMode = "optional"
            elif lowered == "required":
                resolved_mode = "required"
            else:
                raise ValueError(
                    f"CASE_API_AUTH_MODE must be 'optional' or 'required', got {raw_mode!r}"
                )
        else:
            resolved_mode = "required" if bindings else "optional"

        reviewers = frozenset(
            name.strip() for name in os.getenv("CASE_API_REVIEWERS", "").split(",") if name.strip()
        )
        if len({binding.token for binding in bindings}) != len(bindings):
            raise ValueError("Case API bearer tokens must be unique")
        if reviewers and resolved_mode != "required":
            raise ValueError("CASE_API_REVIEWERS requires required authentication")
        if reviewers.difference(binding.analyst_id for binding in bindings):
            raise ValueError("Each CASE_API_REVIEWERS identity needs a bound token")
        return cls(mode=resolved_mode, bindings=tuple(bindings), reviewers=reviewers)

    def authenticate(self, authorization: str | None) -> AuthPrincipal:
        header = (authorization or "").strip()
        if not header:
            if self.mode == "required":
                raise CaseApiAuthError(
                    status.HTTP_401_UNAUTHORIZED,
                    "UNAUTHORIZED",
                    "Missing Authorization Bearer token",
                )
            return AuthPrincipal(authenticated=False, analyst_id=None)

        if self.mode == "optional" and not self.bindings:
            return AuthPrincipal(authenticated=False, analyst_id=None)

        parts = header.split(None, 1)
        if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
            raise CaseApiAuthError(
                status.HTTP_401_UNAUTHORIZED,
                "UNAUTHORIZED",
                "Invalid Authorization header; expected 'Bearer <token>'",
            )

        provided = parts[1].strip()
        matched: TokenBinding | None = None
        for binding in self.bindings:
            if (
                secrets.compare_digest(provided.encode(), binding.token.encode())
                and matched is None
            ):
                matched = binding

        if matched is None:
            raise CaseApiAuthError(
                status.HTTP_401_UNAUTHORIZED,
                "UNAUTHORIZED",
                "Invalid bearer token",
            )
        return AuthPrincipal(
            authenticated=True,
            analyst_id=matched.analyst_id,
            required=self.mode == "required",
            reviewer=matched.analyst_id in self.reviewers,
        )


def enforce_analyst_match(principal: AuthPrincipal, requested_analyst_id: str) -> None:
    if principal.required and principal.analyst_id is None:
        raise CaseApiAuthError(
            status.HTTP_403_FORBIDDEN, "FORBIDDEN", "An analyst-bound token is required"
        )
    if principal.analyst_id is not None and requested_analyst_id != principal.analyst_id:
        raise CaseApiAuthError(
            status.HTTP_403_FORBIDDEN,
            "FORBIDDEN",
            f"Token bound to analyst '{principal.analyst_id}' cannot submit as '{requested_analyst_id}'",
        )


def _resolve_rpm_value(raw: str | None, default: int = 30) -> int:
    if raw is None or not raw.strip():
        return default
    try:
        parsed = int(raw.strip())
    except ValueError as exc:
        raise ValueError(
            f"CASE_API_HYPOTHESIS_RPM must be a non-negative integer, got {raw!r}"
        ) from exc
    if parsed < 0:
        raise ValueError(f"CASE_API_HYPOTHESIS_RPM must be >= 0, got {parsed}")
    return parsed


class SlidingWindowRateLimiter:
    def __init__(
        self,
        rpm: int | None = None,
        *,
        window_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if rpm is not None and rpm < 0:
            raise ValueError(f"hypothesis_rpm must be >= 0, got {rpm}")
        if rpm is None:
            _resolve_rpm_value(os.getenv("CASE_API_HYPOTHESIS_RPM"))
        self._explicit_rpm = rpm
        self._window_seconds = window_seconds
        self._clock = clock
        self._timestamps: deque[float] = deque()
        self._lock = threading.Lock()

    def _effective_rpm(self) -> int:
        if self._explicit_rpm is not None:
            return self._explicit_rpm
        return _resolve_rpm_value(os.getenv("CASE_API_HYPOTHESIS_RPM"))

    def allow(self) -> bool:
        limit = self._effective_rpm()
        if limit == 0:
            return True
        with self._lock:
            now = self._clock()
            cutoff = now - self._window_seconds
            while self._timestamps and self._timestamps[0] <= cutoff:
                self._timestamps.popleft()
            if len(self._timestamps) >= limit:
                return False
            self._timestamps.append(now)
            return True
