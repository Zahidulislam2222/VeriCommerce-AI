"""Store writes for guarded publishing, kept apart from the read-only catalog connector.

The publisher is a separate app with write access installed on one development store.
Its token comes from the client-credentials grant, lives only in this process's memory
and is never stored. Every call is bounded by the same transport limits as catalog reads.
"""

from __future__ import annotations

import html
import re
import threading
import time
from typing import Any

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict

from .settings import Settings
from .shopify_client import ShopifyClient
from .shopify_protocol import GRAPHQL_PATH, OAUTH_EXCHANGE_PATH

PUBLISHER_QUERY_FILE = "publisher_graphql.json"
WRITE_SCOPE = "write_products"


class PublisherQueries(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product: str
    update: str


class PublishRejected(ValueError):
    """The product cannot be published (for example it no longer exists); retrying cannot help."""


class ChangeRefused(PublishRejected):
    """The store validated and refused the write, so it was not applied."""


class WriteOutcomeUnknown(RuntimeError):
    """The write may or may not have been applied; the next attempt must reconcile first."""


def comparable(value: str) -> str:
    """Visible text of a description: Shopify may reformat stored HTML, so compare text, not markup."""
    text = re.sub(r"<[^>]*>", " ", value or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def description_html(text: str) -> str:
    """Approved draft text as escaped HTML paragraphs; no markup from evidence passes through."""
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    return "".join(
        "<p>" + "<br>".join(html.escape(line) for line in part.splitlines()) + "</p>" for part in paragraphs
    )


_tokens: dict[str, tuple[str, float]] = {}
_token_lock = threading.Lock()


class Publisher:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        if not settings.publishing_enabled or settings.publisher_shop is None:
            raise HTTPException(503, "Publishing is not enabled on this server")
        self.settings = settings
        self.transport = transport
        self.shop = settings.publisher_shop
        self.queries = PublisherQueries.model_validate_json(
            (settings.shopify_query_path.parent / PUBLISHER_QUERY_FILE).read_text()
        )
        if not self.queries.product.lstrip().startswith("query "):
            raise ValueError("Publisher read must be a query")
        if (
            not self.queries.update.lstrip().startswith("mutation ")
            or "productUpdate" not in self.queries.update
        ):
            raise ValueError("Publisher write must be the single productUpdate mutation")

        # One client per attempt: token, read, write and read-back share one total time budget,
        # which the settings validator keeps inside the worker's job lease.
        self._client = ShopifyClient(settings, transport)

    def client(self) -> ShopifyClient:
        return self._client

    def forget_token(self) -> None:
        with _token_lock:
            _tokens.pop(self.shop, None)

    def token(self) -> str:
        with _token_lock:
            cached = _tokens.get(self.shop)
            if cached and cached[1] > time.monotonic() + self.settings.shopify_refresh_margin_seconds:
                return cached[0]
            secret = self.settings.publisher_client_secret
            result = self.client().request(
                self.shop,
                OAUTH_EXCHANGE_PATH,
                {
                    "grant_type": "client_credentials",
                    "client_id": self.settings.publisher_client_id,
                    "client_secret": secret.get_secret_value() if secret else "",
                },
            )
            token = result.get("access_token")
            lifetime = result.get("expires_in")
            if not isinstance(token, str) or not token or type(lifetime) is not int or lifetime <= 0:
                raise HTTPException(502, "Publishing store did not return usable credentials")
            if WRITE_SCOPE not in str(result.get("scope", "")).split(","):
                raise HTTPException(403, "The publishing app was not granted product write access")
            _tokens[self.shop] = (token, time.monotonic() + lifetime)
            return token

    def graphql(self, query: str, variables: dict[str, Any], retry_throttled: bool = True) -> dict[str, Any]:
        try:
            result = self.client().request(
                self.shop,
                GRAPHQL_PATH.format(version=self.settings.shopify_api_version),
                {"query": query, "variables": variables},
                self.token(),
                versioned=True,
                retry_throttled=retry_throttled,
            )
        except HTTPException as exc:
            if exc.status_code == 409:
                self.forget_token()  # rotated secret or reinstalled app: fetch a fresh token next time
            raise
        if not isinstance(result.get("data"), dict):
            raise HTTPException(502, "Shopify returned no data")
        return dict(result["data"])

    def read(self, remote_id: str) -> str:
        product = self.graphql(self.queries.product, {"id": remote_id}).get("product")
        if not isinstance(product, dict) or product.get("id") != remote_id:
            raise PublishRejected("The product no longer exists in the store")
        value = product.get("descriptionHtml")
        if not isinstance(value, str) or len(value) > self.settings.publish_max_value_chars:
            raise HTTPException(502, "Store description is invalid or exceeds the configured bound")
        return value

    def write(self, remote_id: str, value: str) -> None:
        """Send one productUpdate, exactly once per call. A transport failure leaves the outcome unknown,
        never 'failed'. A throttled write is not resent here: the job's next attempt reads first and
        re-checks the kill switch before any new request."""
        try:
            data = self.graphql(
                self.queries.update,
                {"product": {"id": remote_id, "descriptionHtml": value}},
                retry_throttled=False,
            )
        except HTTPException as exc:
            if exc.status_code in {403, 409}:
                raise  # credentials refused before any change could apply
            raise WriteOutcomeUnknown("Store write outcome unknown: " + str(exc.detail)) from None
        payload = data.get("productUpdate")
        if not isinstance(payload, dict):
            raise WriteOutcomeUnknown("Store write returned no result")
        errors = payload.get("userErrors")
        if isinstance(errors, list) and errors:
            messages = "; ".join(str(e.get("message", ""))[:200] for e in errors if isinstance(e, dict))
            raise ChangeRefused("The store refused the change: " + (messages or "validation error"))

    def catalog(self) -> list[dict[str, Any]]:
        """Read every product page with the publisher token, using the connector's read-only query."""
        reader = self.client()
        records: list[dict[str, Any]] = []
        cursor: str | None = None
        seen: set[str] = set()
        for _ in range(self.settings.shopify_max_pages):
            data = reader.graphql(
                self.shop,
                self.token(),
                "products",
                {"first": self.settings.shopify_page_size, "after": cursor},
            )
            products = data.get("products", {})
            nodes = products.get("nodes") if isinstance(products, dict) else None
            info = products.get("pageInfo") if isinstance(products, dict) else None
            if not isinstance(nodes, list) or not isinstance(info, dict):
                raise HTTPException(502, "Shopify product page is invalid")
            if len(records) + len(nodes) > self.settings.max_products:
                raise HTTPException(422, "Store catalog exceeds configured synchronization bounds")
            if not all(isinstance(node, dict) for node in nodes):
                # The read is authoritative (a product it omits is retired), so never skip an entry.
                raise HTTPException(502, "Shopify product page is invalid")
            records.extend(nodes)
            if not info.get("hasNextPage"):
                return records
            cursor = info.get("endCursor")
            if not isinstance(cursor, str) or not cursor or cursor in seen:
                raise HTTPException(502, "Shopify pagination cursor is invalid")
            seen.add(cursor)
        raise HTTPException(422, "Shopify pagination exceeded configured page limit")
