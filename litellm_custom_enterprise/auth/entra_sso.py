"""
Microsoft Entra ID SSO Handler

Provides OAuth 2.0 authentication with Microsoft Entra ID (Azure AD),
including JWT validation, JWKS caching, and token management.

Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 5.6, 5.7
"""

import hashlib
import logging
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode

from litellm_custom_enterprise.types.auth import (
    AuthenticationResult,
    EntraTokenClaims,
    TokenCacheEntry,
)

# Configure logging
logger = logging.getLogger(__name__)


class EntraAuthenticationError(Exception):
    """Raised when Entra ID authentication fails."""
    
    def __init__(self, message: str, error_code: str = "auth_error"):
        self.message = message
        self.error_code = error_code
        super().__init__(message)


class TokenExpiredError(EntraAuthenticationError):
    """Raised when a token has expired."""
    
    def __init__(self, message: str = "Token has expired"):
        super().__init__(message, "token_expired")


class TokenInvalidError(EntraAuthenticationError):
    """Raised when a token is invalid."""
    
    def __init__(self, message: str = "Token is invalid"):
        super().__init__(message, "token_invalid")


class EntraSSOHandler:
    """
    Microsoft Entra ID SSO authentication handler.
    
    This class handles OAuth 2.0 authentication with Microsoft Entra ID,
    including:
    - JWKS fetching and caching for signature verification
    - JWT token validation with signature, expiration, and audience checks
    - Claim extraction (sub, email, name, groups)
    - OAuth2 authorization URL generation
    - Authorization code exchange
    - Token caching for performance
    
    Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 5.6, 5.7
    
    Attributes:
        tenant_id: Microsoft Entra ID tenant ID
        client_id: Application (client) ID
        client_secret: Client secret for confidential clients
        redirect_uri: OAuth redirect URI
        jwks_uri: JWKS endpoint URL
        issuer: Expected token issuer
    """
    
    def __init__(
        self,
        tenant_id: str,
        client_id: str,
        client_secret: Optional[str] = None,
        redirect_uri: Optional[str] = None,
        jwks_uri: Optional[str] = None,
        cache_ttl: int = 300,  # 5 minutes default cache TTL
    ):
        """
        Initialize the EntraSSOHandler.
        
        Args:
            tenant_id: Microsoft Entra ID tenant ID.
            client_id: Application (client) ID.
            client_secret: Client secret for confidential clients.
            redirect_uri: OAuth redirect URI.
            jwks_uri: Custom JWKS URI (defaults to Microsoft's endpoint).
            cache_ttl: Token cache TTL in seconds.
        """
        self.tenant_id = tenant_id
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self.cache_ttl = cache_ttl
        
        # Microsoft Entra ID endpoints
        self.authority = f"https://login.microsoftonline.com/{tenant_id}"
        self.jwks_uri = jwks_uri or f"{self.authority}/discovery/v2.0/keys"
        self.issuer = f"{self.authority}/v2.0"
        self.authorization_endpoint = f"{self.authority}/oauth2/v2.0/authorize"
        self.token_endpoint = f"{self.authority}/oauth2/v2.0/token"
        
        # Caches
        self._jwks_cache: Optional[Dict[str, Any]] = None
        self._jwks_cache_time: float = 0
        self._jwks_cache_ttl: int = 3600  # 1 hour for JWKS
        self._token_cache: Dict[str, TokenCacheEntry] = {}
        
        # HTTP handler (lazy import to avoid circular deps)
        self._http_handler: Optional[Any] = None
    
    async def _get_http_handler(self) -> Any:
        """Get or create the HTTP handler."""
        if self._http_handler is None:
            try:
                from litellm.llms.custom_httpx.http_handler import AsyncHTTPHandler
                self._http_handler = AsyncHTTPHandler(timeout=30.0)
            except ImportError:
                import httpx
                self._http_handler = httpx.AsyncClient(timeout=30.0)
        return self._http_handler
    
    async def _fetch_jwks(self) -> Dict[str, Any]:
        """
        Fetch JWKS from Microsoft Entra ID.
        
        Returns:
            The JWKS document containing signing keys.
        
        Raises:
            EntraAuthenticationError: If JWKS fetch fails.
        """
        now = time.time()
        
        # Return cached JWKS if still valid
        if (
            self._jwks_cache is not None
            and now - self._jwks_cache_time < self._jwks_cache_ttl
        ):
            return self._jwks_cache
        
        try:
            http = await self._get_http_handler()
            response = await http.get(self.jwks_uri)
            
            if response.status_code != 200:
                raise EntraAuthenticationError(
                    f"Failed to fetch JWKS: HTTP {response.status_code}",
                    "jwks_fetch_error"
                )
            
            jwks = response.json()
            self._jwks_cache = jwks
            self._jwks_cache_time = now
            
            logger.debug(f"Fetched JWKS with {len(jwks.get('keys', []))} keys")
            return jwks
            
        except EntraAuthenticationError:
            raise
        except Exception as e:
            logger.exception(f"Failed to fetch JWKS: {e}")
            raise EntraAuthenticationError(
                f"Failed to fetch JWKS: {str(e)}",
                "jwks_fetch_error"
            )
    
    def _get_signing_key(self, jwks: Dict[str, Any], kid: str) -> Any:
        """
        Get the signing key from JWKS by key ID.
        
        Args:
            jwks: The JWKS document.
            kid: The key ID from the JWT header.
        
        Returns:
            The RSA public key for verification.
        
        Raises:
            TokenInvalidError: If key is not found.
        """
        try:
            from cryptography.hazmat.primitives.asymmetric import rsa
            from cryptography.hazmat.backends import default_backend
            import base64
            
            for key in jwks.get("keys", []):
                if key.get("kid") == kid:
                    # Build RSA public key from JWK
                    if key.get("kty") != "RSA":
                        continue
                    
                    # Decode the modulus and exponent
                    n = int.from_bytes(
                        base64.urlsafe_b64decode(key["n"] + "=="),
                        byteorder="big"
                    )
                    e = int.from_bytes(
                        base64.urlsafe_b64decode(key["e"] + "=="),
                        byteorder="big"
                    )
                    
                    # Create RSA public key
                    from cryptography.hazmat.primitives.asymmetric.rsa import (
                        RSAPublicNumbers,
                    )
                    public_numbers = RSAPublicNumbers(e, n)
                    public_key = public_numbers.public_key(default_backend())
                    
                    return public_key
            
            raise TokenInvalidError(f"Key with kid '{kid}' not found in JWKS")
            
        except TokenInvalidError:
            raise
        except Exception as e:
            logger.exception(f"Failed to get signing key: {e}")
            raise TokenInvalidError(f"Failed to get signing key: {str(e)}")
    
    def _get_token_cache_key(self, token: str) -> str:
        """Generate a cache key for a token."""
        return hashlib.sha256(token.encode()).hexdigest()[:32]
    
    def _get_cached_claims(self, token: str) -> Optional[EntraTokenClaims]:
        """
        Get cached claims for a token.
        
        Requirements: 5.7
        
        Args:
            token: The JWT token.
        
        Returns:
            Cached claims if valid, None otherwise.
        """
        cache_key = self._get_token_cache_key(token)
        entry = self._token_cache.get(cache_key)
        
        if entry is None:
            return None
        
        now = int(time.time())
        if now >= entry.expires_at:
            # Cache entry expired
            del self._token_cache[cache_key]
            return None
        
        return entry.claims
    
    def _cache_claims(self, token: str, claims: EntraTokenClaims) -> None:
        """
        Cache validated token claims.
        
        Requirements: 5.7
        
        Args:
            token: The JWT token.
            claims: The validated claims.
        """
        cache_key = self._get_token_cache_key(token)
        now = int(time.time())
        
        # Cache until token expiration or cache TTL, whichever is sooner
        expires_at = min(claims.exp, now + self.cache_ttl)
        
        self._token_cache[cache_key] = TokenCacheEntry(
            claims=claims,
            cached_at=now,
            expires_at=expires_at
        )
        
        # Clean up old cache entries periodically
        if len(self._token_cache) > 1000:
            self._cleanup_token_cache()
    
    def _cleanup_token_cache(self) -> None:
        """Remove expired entries from token cache."""
        now = int(time.time())
        expired_keys = [
            key for key, entry in self._token_cache.items()
            if now >= entry.expires_at
        ]
        for key in expired_keys:
            del self._token_cache[key]
    
    def invalidate_token_cache(self, token: Optional[str] = None) -> None:
        """
        Invalidate token cache.
        
        Args:
            token: Specific token to invalidate, or None to clear all.
        """
        if token is None:
            self._token_cache.clear()
        else:
            cache_key = self._get_token_cache_key(token)
            self._token_cache.pop(cache_key, None)
    
    async def validate_token(self, token: str) -> EntraTokenClaims:
        """
        Validate a JWT token and extract claims.
        
        Requirements: 5.2, 5.3, 5.5, 5.7
        
        Args:
            token: The JWT token to validate.
        
        Returns:
            The validated token claims.
        
        Raises:
            TokenExpiredError: If the token has expired.
            TokenInvalidError: If the token is invalid.
            EntraAuthenticationError: If validation fails.
        """
        # Check cache first (Requirement 5.7)
        cached_claims = self._get_cached_claims(token)
        if cached_claims is not None:
            logger.debug("Returning cached token claims")
            return cached_claims
        
        try:
            import jwt
            
            # Decode header without verification to get kid
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            
            if not kid:
                raise TokenInvalidError("Token missing key ID (kid)")
            
            # Fetch JWKS and get signing key
            jwks = await self._fetch_jwks()
            public_key = self._get_signing_key(jwks, kid)
            
            # Decode and validate token
            payload = jwt.decode(
                token,
                public_key,
                algorithms=["RS256"],
                audience=self.client_id,
                issuer=self.issuer,
                options={
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_aud": True,
                    "verify_iss": True,
                }
            )
            
            # Extract claims (Requirement 5.3)
            claims = EntraTokenClaims(
                sub=payload.get("sub", ""),
                oid=payload.get("oid", payload.get("sub", "")),
                email=payload.get("email") or payload.get("preferred_username"),
                name=payload.get("name"),
                preferred_username=payload.get("preferred_username"),
                groups=payload.get("groups", []),
                roles=payload.get("roles", []),
                tid=payload.get("tid", self.tenant_id),
                aud=payload.get("aud", self.client_id),
                iss=payload.get("iss", self.issuer),
                exp=payload.get("exp", 0),
                iat=payload.get("iat", 0),
            )
            
            # Cache the validated claims (Requirement 5.7)
            self._cache_claims(token, claims)
            
            logger.debug(f"Validated token for user {claims.sub}")
            return claims
            
        except jwt.ExpiredSignatureError:
            raise TokenExpiredError("Token has expired")
        except jwt.InvalidAudienceError:
            raise TokenInvalidError("Invalid token audience")
        except jwt.InvalidIssuerError:
            raise TokenInvalidError("Invalid token issuer")
        except jwt.InvalidSignatureError:
            raise TokenInvalidError("Invalid token signature")
        except jwt.DecodeError as e:
            raise TokenInvalidError(f"Failed to decode token: {str(e)}")
        except (TokenExpiredError, TokenInvalidError):
            raise
        except Exception as e:
            logger.exception(f"Token validation failed: {e}")
            raise EntraAuthenticationError(
                f"Token validation failed: {str(e)}",
                "validation_error"
            )
    
    async def validate_token_safe(self, token: str) -> AuthenticationResult:
        """
        Validate a token and return a result object.
        
        This is a safe wrapper that catches exceptions and returns
        an AuthenticationResult instead of raising.
        
        Args:
            token: The JWT token to validate.
        
        Returns:
            AuthenticationResult with success status and claims or error.
        """
        try:
            claims = await self.validate_token(token)
            return AuthenticationResult(
                success=True,
                claims=claims,
                error_code=None,
                error_message=None
            )
        except TokenExpiredError as e:
            return AuthenticationResult(
                success=False,
                claims=None,
                error_code=e.error_code,
                error_message=e.message
            )
        except TokenInvalidError as e:
            return AuthenticationResult(
                success=False,
                claims=None,
                error_code=e.error_code,
                error_message=e.message
            )
        except EntraAuthenticationError as e:
            return AuthenticationResult(
                success=False,
                claims=None,
                error_code=e.error_code,
                error_message=e.message
            )
        except Exception as e:
            return AuthenticationResult(
                success=False,
                claims=None,
                error_code="auth_error",
                error_message=str(e)
            )
    
    def get_authorization_url(
        self,
        redirect_uri: Optional[str] = None,
        state: Optional[str] = None,
        scope: Optional[List[str]] = None,
        nonce: Optional[str] = None,
        prompt: Optional[str] = None,
    ) -> str:
        """
        Generate OAuth2 authorization URL.
        
        Requirements: 5.1
        
        Args:
            redirect_uri: Override redirect URI.
            state: State parameter for CSRF protection.
            scope: OAuth scopes to request.
            nonce: Nonce for ID token validation.
            prompt: Login prompt behavior (login, consent, select_account).
        
        Returns:
            The authorization URL to redirect the user to.
        """
        redirect = redirect_uri or self.redirect_uri
        if not redirect:
            raise ValueError("redirect_uri is required")
        
        # Default scopes
        if scope is None:
            scope = ["openid", "profile", "email"]
        
        params = {
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": redirect,
            "scope": " ".join(scope),
            "response_mode": "query",
        }
        
        if state:
            params["state"] = state
        if nonce:
            params["nonce"] = nonce
        if prompt:
            params["prompt"] = prompt
        
        return f"{self.authorization_endpoint}?{urlencode(params)}"
    
    async def exchange_code_for_token(
        self,
        code: str,
        redirect_uri: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Exchange authorization code for tokens.
        
        Requirements: 5.1, 5.6
        
        Args:
            code: The authorization code from the callback.
            redirect_uri: The redirect URI used in the authorization request.
        
        Returns:
            Token response containing access_token, id_token, refresh_token, etc.
        
        Raises:
            EntraAuthenticationError: If token exchange fails.
        """
        redirect = redirect_uri or self.redirect_uri
        if not redirect:
            raise ValueError("redirect_uri is required")
        
        if not self.client_secret:
            raise ValueError("client_secret is required for code exchange")
        
        data = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "code": code,
            "redirect_uri": redirect,
            "grant_type": "authorization_code",
        }
        
        try:
            http = await self._get_http_handler()
            response = await http.post(
                self.token_endpoint,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"}
            )
            
            if response.status_code != 200:
                error_data = response.json()
                error_msg = error_data.get("error_description", "Token exchange failed")
                raise EntraAuthenticationError(error_msg, "token_exchange_error")
            
            return response.json()
            
        except EntraAuthenticationError:
            raise
        except Exception as e:
            logger.exception(f"Token exchange failed: {e}")
            raise EntraAuthenticationError(
                f"Token exchange failed: {str(e)}",
                "token_exchange_error"
            )
    
    async def refresh_token(self, refresh_token: str) -> Dict[str, Any]:
        """
        Refresh an access token using a refresh token.
        
        Requirements: 5.6
        
        Args:
            refresh_token: The refresh token.
        
        Returns:
            Token response with new access_token and optionally new refresh_token.
        
        Raises:
            EntraAuthenticationError: If token refresh fails.
        """
        if not self.client_secret:
            raise ValueError("client_secret is required for token refresh")
        
        data = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }
        
        try:
            http = await self._get_http_handler()
            response = await http.post(
                self.token_endpoint,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"}
            )
            
            if response.status_code != 200:
                error_data = response.json()
                error_msg = error_data.get("error_description", "Token refresh failed")
                raise EntraAuthenticationError(error_msg, "token_refresh_error")
            
            return response.json()
            
        except EntraAuthenticationError:
            raise
        except Exception as e:
            logger.exception(f"Token refresh failed: {e}")
            raise EntraAuthenticationError(
                f"Token refresh failed: {str(e)}",
                "token_refresh_error"
            )
