"""Response headers that Django 5.2 does not set by itself."""

# Only these exact packages, because everybody can publish on this CDN.
CDN = "https://cdn.jsdelivr.net/npm"
BOOTSTRAP = f"{CDN}/bootstrap@5.3.9/"
CHART_JS = f"{CDN}/chart.js@4.5.1/"

CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        f"script-src 'self' {BOOTSTRAP} {CHART_JS}",
        # Progress bars get their width from a style attribute.
        f"style-src 'self' 'unsafe-inline' {BOOTSTRAP}",
        "img-src 'self' data:",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
PERMISSIONS_POLICY = "camera=(), geolocation=(), microphone=(self), payment=()"


class SecurityHeadersMiddleware:
    """Blocks foreign scripts, and keeps private pages out of shared caches and the back button."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            response.headers.setdefault("Cache-Control", "private, no-store")
        return response
