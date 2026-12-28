# Rate Limiting

OrmAI can throttle tool calls per principal with the middleware in
`ormai.middleware.rate_limit`. The same `RateLimiter` is used by both the MCP
server and the FastAPI router.

## What Is Limited

`RateLimiter` checks three fixed windows per request. The key is built from the
principal's tenant and user, so each tenant+user pair gets its own counters:

| Window | Default | Key suffix |
|--------|---------|------------|
| Burst | 10 requests / 10 seconds | `burst` |
| Minute | 60 requests / 60 seconds | `minute` |
| Hour | 1000 requests / 3600 seconds | `hour` |

The burst, minute and hour limits are checked in that order. The `key_prefix`
(default `ormai`) namespaces all keys.

## Configuration

```python
from ormai.middleware.rate_limit import (
    InMemoryBackend,
    RateLimitConfig,
    RateLimiter,
)

limiter = RateLimiter(
    config=RateLimitConfig(
        requests_per_minute=60,
        requests_per_hour=1000,
        burst_limit=10,
        key_prefix="ormai",
    ),
    backend=InMemoryBackend(),
)
```

`RateLimitConfig` validates its values: `requests_per_minute >= 1`,
`requests_per_hour >= requests_per_minute`, and `burst_limit >= 1`.

The shorthand helper creates the same in-memory limiter:

```python
from ormai.middleware.rate_limit import create_rate_limiter

limiter = create_rate_limiter(
    requests_per_minute=60,
    requests_per_hour=1000,
    burst_limit=10,
)
```

## Checking a Request

```python
from ormai.core.context import Principal
from ormai.middleware.rate_limit import RateLimitError

principal = Principal(tenant_id="tenant-1", user_id="user-1")

result = await limiter.check(principal)
if not result.allowed:
    raise RateLimitError(
        "Rate limit exceeded",
        limit=result.limit,
        window_seconds=result.window_seconds,
        retry_after=result.retry_after,
    )
```

Or let `check_and_raise` raise for you:

```python
try:
    await limiter.check_and_raise(principal, tool_name="db.query")
except RateLimitError as exc:
    print(exc.limit, exc.window_seconds, exc.retry_after)
```

`RateLimitError` carries `limit`, `window_seconds` and `retry_after` (seconds
until the active window resets, or the full window when the backend cannot
report a TTL). `RateLimitResult` also exposes `allowed`, `current_count`,
`limit`, `window_seconds`, `retry_after` and the `key`.

## Wiring Into MCP

Pass the limiter to `McpServerFactory`; every MCP tool call checks the limit
before executing the tool and raises `RateLimitError` through the tool error
path when it is exceeded.

```python
from ormai.mcp import McpServerFactory

server = McpServerFactory(
    toolset=toolset,
    auth=auth_function,
    rate_limiter=limiter,
).build()
```

## Wiring Into FastAPI

Pass the limiter to `create_ormai_router` or `mount_ormai`:

```python
from ormai.integrations.fastapi import create_ormai_router

router = create_ormai_router(
    toolset=toolset,
    get_principal=get_principal,
    rate_limiter=limiter,
)
```

When a FastAPI tool call is limited, the router returns HTTP 429 with a
`Retry-After` header and a JSON detail containing `error`,
`message` and `retry_after`:

```json
{
  "detail": {
    "error": "rate_limit_exceeded",
    "message": "Rate limit exceeded: ...",
    "retry_after": 30.0
  }
}
```

## Backend Scope

`InMemoryBackend` keeps counters in each process's memory. It is suitable for
single-process deployments and development. In a multi-process or multi-instance
deployment each process has its own counters, so use a shared implementation of
`RateLimitBackend` if limits must apply across all instances.
