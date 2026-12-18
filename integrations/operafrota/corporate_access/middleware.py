from django.contrib.auth import logout
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import resolve, Resolver404
from .security import is_verified


class CorporateGateMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        try:
            match = resolve(path)
            public = match.namespace == "corporate_access" and match.url_name in {
                "login",
                "register",
                "recover",
                "verify",
                "reset",
                "logout",
            }
        except Resolver404:
            public = False
        public = public or path == "/healthz"
        if not public and not is_verified(request.user):
            if request.user.is_authenticated:
                logout(request)
            if path.startswith("/api/") or path.startswith("/media/"):
                response = JsonResponse(
                    {"error": "Entre com um e-mail Localiza confirmado."}, status=401
                )
            else:
                response = redirect("corporate_access:login")
        else:
            response = self.get_response(request)
        response["Cache-Control"] = "private, no-store, max-age=0"
        response["X-Robots-Tag"] = "noindex, nofollow, noarchive"
        # Send only the origin: never the token path, while keeping browser form
        # Origin headers compatible with Django's CSRF validation.
        response["Referrer-Policy"] = "strict-origin"
        response["X-Content-Type-Options"] = "nosniff"
        if path.startswith("/acesso/"):
            response["Content-Security-Policy"] = (
                "default-src 'self'; style-src 'self'; script-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
            )
        return response
