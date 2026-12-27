"""Phase 1 integration tests for PWA static shell, manifest, and service worker."""

from httpx import AsyncClient


async def test_pwa_shell_and_static_assets_served(client: AsyncClient) -> None:
    """FastAPI must serve the PWA shell, CSS tokens, manifest, SW, and offline page."""
    index_resp = await client.get("/")
    assert index_resp.status_code == 200
    assert "text/html" in index_resp.headers["content-type"]
    assert "Your cravings." in index_resp.text
    assert "/manifest.json" in index_resp.text

    manifest_resp = await client.get("/manifest.json")
    assert manifest_resp.status_code == 200
    manifest = manifest_resp.json()
    assert manifest["display"] == "standalone"
    assert manifest["theme_color"] == "#FF5A1F"
    assert manifest["background_color"] == "#F8F8F6"
    icons = manifest["icons"]
    assert any(i["sizes"] == "192x192" and i["type"] == "image/png" for i in icons)
    assert any(i["sizes"] == "512x512" and i["purpose"] == "any" for i in icons)
    assert any(i["sizes"] == "512x512" and i["purpose"] == "maskable" for i in icons)

    sw_resp = await client.get("/sw.js")
    assert sw_resp.status_code == 200
    assert "twiggy-genie-shell-v15" in sw_resp.text
    assert "/api/" in sw_resp.text
    assert "/mcp" in sw_resp.text
    assert "Authorization" in sw_resp.text
    assert "/static/js/main.js" in sw_resp.text
    assert "/static/js/api/agent.js" in sw_resp.text
    assert "/static/js/components/checkoutModal.js" in sw_resp.text

    offline_resp = await client.get("/offline.html")
    assert offline_resp.status_code == 200
    assert "No orders can be placed while offline" in offline_resp.text

    for asset_path in (
        "/static/css/tokens.css",
        "/static/css/layout.css",
        "/static/css/components.css",
        "/static/icons/icon.svg",
        "/static/icons/icon-192.png",
        "/static/icons/icon-512.png",
        "/static/icons/icon-maskable-512.png",
        "/static/js/state.js",
        "/static/js/main.js",
        "/static/js/api/client.js",
        "/static/js/api/auth.js",
        "/static/js/api/catalog.js",
        "/static/js/api/cart.js",
        "/static/js/api/orders.js",
        "/static/js/api/agent.js",
        "/static/js/components/foodMedia.js",
        "/static/js/components/profileModal.js",
        "/static/js/components/restaurants.js",
        "/static/js/components/menuModal.js",
        "/static/js/components/cartDrawer.js",
        "/static/js/components/checkoutModal.js",
        "/static/js/components/ordersView.js",
        "/static/images/dosa.svg",
        "/static/images/biryani.svg",
        "/static/images/plate.svg",
    ):
        asset_resp = await client.get(asset_path)
        assert asset_resp.status_code == 200, f"Missing static asset: {asset_path}"

