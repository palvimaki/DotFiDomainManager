# Connecting a catch/register provider

dotfi separates domain acquisition from everything else. You bring your own dropcatch service and/or registrar CLI — dotfi handles the rest.

## How it works

```
Telegram /catch or /register
        |
  CatchProvider.catch() or .register()
        |
  Your scripts/API calls run
        |
  On result, POST to local API:
    /api/caught        -> success pipeline (CF zone, DNS, lander, Telegram)
    /api/caught/failed -> failure alert (Telegram)
```

## Option 1: Shell scripts (default)

The default ScriptCatchProvider calls shell scripts:

- scripts/register.sh <account> <domain_sld> — register an available domain
- scripts/catch.sh <account> <domain_sld> — catch a dropping domain

Edit these scripts to call your registrar's CLI tools or API. The scripts must POST results back:

```bash
# On success:
curl -s -X POST "http://localhost:8000/api/caught" \
    -H "Content-Type: application/json" \
    -d '{"domain": "example.fi"}'

# On failure:
curl -s -X POST "http://localhost:8000/api/caught/failed" \
    -H "Content-Type: application/json" \
    -d '{"domain": "example.fi"}'
```

## Option 2: Custom Python provider

For tighter integration, implement CatchProviderBase:

```python
from src.connectors.catch_provider_base import AcquireResult, CatchProviderBase

class MyServiceProvider(CatchProviderBase):
    async def register(self, domain: str, **kwargs) -> AcquireResult:
        response = await my_api_client.register(f"{domain}.fi")
        return AcquireResult(success=response.ok, domain=f"{domain}.fi", message=response.status)

    async def catch(self, domain: str, drop_time: str | None = None, **kwargs) -> AcquireResult:
        response = await my_api_client.catch(f"{domain}.fi", drop_time=drop_time)
        return AcquireResult(success=True, domain=f"{domain}.fi", message="catch submitted")
```

Then update the provider loader in src/telegram/handlers_domains.py:

```python
def _get_provider():
    from src.connectors.catch_provider_myservice import MyServiceProvider
    return MyServiceProvider()
```

## What happens after acquisition

Once /api/caught receives a success POST, dotfi automatically:

1. Creates the domain record (state: acquired)
2. Sends Telegram notification
3. Queues tasks: Cloudflare zone, DNS template, nameservers, lander
4. Worker executes tasks every 10 minutes
5. Domain progresses: acquired -> provisioned -> lander_ready

## Security

If your API is exposed beyond localhost, set CATCH_API_KEY in .env.
