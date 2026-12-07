from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import authenticate, get_user_model
import requests as http_requests
import re

from .serializers import RegisterSerializer, LoginSerializer, UserSerializer

User = get_user_model()


def get_tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {
        "refresh": str(refresh),
        "access":  str(refresh.access_token),
    }


# ── Standard register ──────────────────────────────────────────────────────────
class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        if serializer.is_valid():
            user   = serializer.save()
            tokens = get_tokens_for_user(user)
            return Response(
                {
                    "user":    UserSerializer(user).data,
                    "tokens":  tokens,
                    "message": "Registration successful",
                },
                status=status.HTTP_201_CREATED,
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


# ── Standard login ─────────────────────────────────────────────────────────────
class LoginView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        if serializer.is_valid():
            user = authenticate(
                username=serializer.validated_data["username"],
                password=serializer.validated_data["password"],
            )
            if user:
                tokens = get_tokens_for_user(user)
                return Response(
                    {
                        "user":    UserSerializer(user).data,
                        "tokens":  tokens,
                        "message": "Login successful",
                    }
                )
            return Response(
                {"error": "Invalid username or password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


# ── Google OAuth ───────────────────────────────────────────────────────────────
class GoogleLoginView(APIView):
    """
    1. Frontend sends Google access_token after user clicks "Continue with Google".
    2. We verify it with Google's userinfo endpoint to get email + name.
    3. If user already exists → log in, return tokens + needs_username=False.
    4. If brand new user → create with a TEMP username, return tokens + needs_username=True.
       Frontend will redirect to /complete-profile to let them pick a real username.
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        google_token = request.data.get("access_token", "").strip()
        if not google_token:
            return Response(
                {"error": "Google access_token is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Verify with Google
        try:
            resp = http_requests.get(
                "https://www.googleapis.com/oauth2/v3/userinfo",
                headers={"Authorization": f"Bearer {google_token}"},
                timeout=10,
            )
        except http_requests.RequestException:
            return Response(
                {"error": "Could not reach Google to verify your account. Check your connection."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if resp.status_code != 200:
            return Response(
                {"error": "Invalid or expired Google token. Please sign in again."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        google_data = resp.json()
        google_id   = google_data.get("sub", "")
        email       = google_data.get("email", "").lower().strip()
        full_name   = google_data.get("name", "")
        picture     = google_data.get("picture", "")

        if not email:
            return Response(
                {"error": "Google did not return an email address."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Check if this user already exists
        try:
            user       = User.objects.get(email=email)
            is_new     = False
            # Existing Google user — check if they still have a temp username
            needs_username = user.username.startswith("google_user_")
        except User.DoesNotExist:
            # Brand new user — create with temp username
            temp_username = _temp_username(email)
            name_parts    = full_name.split(" ", 1)
            user = User.objects.create(
                email=email,
                username=temp_username,
                first_name=name_parts[0] if name_parts else "",
                last_name=name_parts[1] if len(name_parts) > 1 else "",
                is_active=True,
            )
            user.set_unusable_password()
            user.save()
            is_new         = True
            needs_username = True

        tokens = get_tokens_for_user(user)

        return Response(
            {
                "user":           UserSerializer(user).data,
                "tokens":         tokens,
                "needs_username": needs_username,   # ← frontend checks this to redirect
                "is_new_user":    is_new,
                "avatar":         picture,
                "message":        "Google login successful",
            },
            status=status.HTTP_200_OK,
        )


def _temp_username(email: str) -> str:
    """Creates a guaranteed-unique temp username. Starts with 'google_user_' so
    we can detect incomplete profiles later."""
    base    = re.sub(r"[^a-zA-Z0-9]", "", email.split("@")[0])[:10] or "user"
    counter = 1
    candidate = f"google_user_{base}"
    while User.objects.filter(username=candidate).exists():
        candidate = f"google_user_{base}{counter}"
        counter  += 1
    return candidate


# ── Set username (profile completion) ─────────────────────────────────────────
class SetUsernameView(APIView):
    """
    Called from the /complete-profile page.
    Authenticated user (already has tokens from Google login) sends their
    chosen username. We validate it and save it.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        username = request.data.get("username", "").strip()

        if not username:
            return Response(
                {"error": "Username is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(username) < 3:
            return Response(
                {"error": "Username must be at least 3 characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(username) > 30:
            return Response(
                {"error": "Username must be 30 characters or less."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not re.match(r"^[a-zA-Z0-9_]+$", username):
            return Response(
                {"error": "Username can only contain letters, numbers, and underscores."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Check uniqueness — exclude current user so they can re-submit theirs
        if User.objects.filter(username=username).exclude(pk=request.user.pk).exists():
            return Response(
                {"error": "This username is already taken. Please choose another."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        request.user.username = username
        request.user.save(update_fields=["username"])

        return Response(
            {
                "user":    UserSerializer(request.user).data,
                "message": "Username set successfully.",
            },
            status=status.HTTP_200_OK,
        )


# ── Check username availability (live) ────────────────────────────────────────
class CheckUsernameView(APIView):
    """
    Called while user is typing in the complete-profile form.
    Returns available: true/false so we can show a real-time tick/cross.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        username = request.query_params.get("username", "").strip()
        if not username or len(username) < 3:
            return Response({"available": False, "message": ""})

        if not re.match(r"^[a-zA-Z0-9_]+$", username):
            return Response({
                "available": False,
                "message": "Only letters, numbers and underscores allowed.",
            })

        taken = User.objects.filter(username=username).exclude(pk=request.user.pk).exists()
        return Response({
            "available": not taken,
            "message":   "" if not taken else "Username already taken.",
        })


# ── Profile ────────────────────────────────────────────────────────────────────
class ProfileView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def put(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


# ── Logout ─────────────────────────────────────────────────────────────────────
class LogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        try:
            token = RefreshToken(request.data["refresh"])
            token.blacklist()
            return Response({"message": "Logged out successfully."})
        except Exception:
            return Response(
                {"error": "Invalid token."},
                status=status.HTTP_400_BAD_REQUEST,
            )