# Marketplace Connectors

dotfi supports listing domains on multiple aftermarket platforms via a unified interface.
Each marketplace has its own connector that implements `MarketplaceBase`.

## Supported Marketplaces

| Marketplace | Protocol | Auth | Status |
|---|---|---|---|
| **Sedo** | SOAP/XML | Partner ID + Sign Key | Full implementation |
| **GoDaddy/Afternic** | REST/JSON | sso-key (API key + secret) | Full implementation |
| **Dan.com** | REST/JSON | Token auth | Full implementation |

## Setup

Add the relevant API credentials to your `.env` file. Only marketplaces with configured credentials will be active.

### Sedo

1. Apply for partner API access at [api.sedo.com](https://api.sedo.com)
2. Set in `.env`:
   ```
   SEDO_USERNAME=your_username
   SEDO_PASSWORD=your_password
   SEDO_PARTNER_ID=your_partner_id
   SEDO_SIGN_KEY=your_sign_key
   ```

### GoDaddy / Afternic

Afternic is owned by GoDaddy. Listing via GoDaddy API automatically syndicates to Afternic and GoDaddy domain search.

1. Get API credentials at [developer.godaddy.com](https://developer.godaddy.com)
2. Set in `.env`:
   ```
   GODADDY_API_KEY=your_key
   GODADDY_API_SECRET=your_secret
   GODADDY_API_ENV=production
   ```
   Use `GODADDY_API_ENV=ote` for the test/sandbox environment.

### Dan.com

1. Get your API token from Dan.com account settings
2. Set in `.env`:
   ```
   DAN_API_TOKEN=your_token
   ```

## Telegram Commands

### `/market` — unified marketplace interface

```
/market status                          — show which marketplaces are configured
/market list domain.fi 500              — list on ALL configured marketplaces
/market list domain.fi 500 sedo         — list on Sedo only
/market update domain.fi 800            — update price on all marketplaces
/market update domain.fi 800 godaddy    — update on GoDaddy only
/market remove domain.fi                — remove from all marketplaces
/market remove domain.fi dan            — remove from Dan.com only
/market show domain.fi                  — check listing status across all marketplaces
```

### `/sedo` — legacy shortcut

```
/sedo domain.fi 3500  — list on Sedo at fixed price (min EUR 2500)
```

## Adding a Custom Marketplace Connector

1. Create `src/connectors/marketplace_yourplatform.py`
2. Implement the `MarketplaceBase` interface:

```python
from src.connectors.marketplace_base import (
    Listing, MarketplaceBase, MarketplaceError, register_marketplace,
)
from src.app.settings import settings


@register_marketplace
class YourMarketplace(MarketplaceBase):
    name = "yourplatform"  # used in /market commands

    def is_configured(self) -> bool:
        return bool(settings.your_api_key)

    def list_domain(self, domain, price, *, min_price=None,
                    fixed_price=False, currency="EUR"):
        # Call your API to create a listing
        # Return a Listing dataclass
        ...

    def update_listing(self, domain, price, *, min_price=None,
                       fixed_price=False):
        # Call your API to update listing price
        ...

    def remove_listing(self, domain):
        # Call your API to remove the listing
        ...

    def get_listing(self, domain):
        # Return Listing or None
        ...

    def get_all_listings(self):
        # Return list[Listing]
        ...
```

3. Add settings to `src/app/settings.py`:
```python
your_api_key: str = os.getenv("YOUR_API_KEY", "")
```

4. Add the import to `src/telegram/handlers_marketplace.py` in `_import_marketplaces()`:
```python
import src.connectors.marketplace_yourplatform  # noqa: F401
```

5. Add env vars to `.env.example`

The connector auto-registers via the `@register_marketplace` decorator and becomes
immediately available in all `/market` commands.
