#!/usr/bin/env python3
"""
Pinterest API v5 client for the FunHaus project.

Status: PREPARATION — Trial access for app "FunHaus" (client ID 1626069) is
still pending Pinterest review (as of 2026-10-19). This module has NOT been
tested against the live API. Every endpoint path, parameter name and flow
below was verified against the official Pinterest developer docs
(developers.pinterest.com) on 2026-10-19; anything still uncertain is marked
with a `# VERIFY:` comment.

Endpoint / flow corrections vs. the initial draft spec (per official docs):
  * Media upload endpoint is POST /v5/media (NOT /v5/media/uploads).
  * The file upload to the pre-signed S3 URL is an HTTP POST multipart form
    (every upload_parameter as a form field + the file as the "file" field),
    NOT a PUT of raw bytes.
  * There is NO media-upload step for image pins and NO source_type "media_id".
    Image pins are created directly via POST /v5/pins with
    media_source {"source_type": "image_url", "url": ...} or
    {"source_type": "image_base64", "data": ..., "content_type": ...}.
    The upload flow (register -> upload -> poll -> video_id) is for VIDEO pins.
  * Poll endpoint is GET /v5/media/{media_id} (NOT /v5/media/uploads/{id}).

Secrets: client_id is public and hardcoded (1626069). client_secret and all
tokens come from environment variables or the token JSON file — never from
code, and never printed to logs.

Requires: requests
"""

import base64
import json
import os
import time
from urllib.parse import urlencode

import requests

# ----------------------------------------------------------------------------
# Constants
# ----------------------------------------------------------------------------

API_BASE = "https://api.pinterest.com/v5"
AUTHORIZE_URL = "https://www.pinterest.com/oauth/"
TOKEN_URL = f"{API_BASE}/oauth/token"

# Public app identifier for "FunHaus" (https://developers.pinterest.com/apps/1626069/).
# Safe to hardcode: the client_id alone grants nothing.
CLIENT_ID = "1626069"

DEFAULT_SCOPES = [
    "boards:read",
    "boards:write",
    "pins:read",
    "pins:write",
    "user_accounts:read",
]

# Refresh a few minutes before the real expiry so a slow request can't race it.
TOKEN_REFRESH_LEEWAY_SECS = 300

# Where tokens live by default. Override with PINTEREST_TOKEN_PATH.
# This file contains secrets — never commit it, never print its contents.
DEFAULT_TOKEN_PATH = os.path.expanduser(
    "~/workspace/goals/funhaus-pinterest-channel-growth/"
    "hidden_files/pinterest-api/tokens.json"
)


class PinterestAPIError(Exception):
    """Raised when the Pinterest API returns an error response."""

    def __init__(self, status_code, api_code=None, message=""):
        self.status_code = status_code
        self.api_code = api_code
        super().__init__(f"Pinterest API error {status_code} (code {api_code}): {message}")


def _redacted_tokens(data):
    """Return a copy of a token dict safe for logging (no secret values)."""
    safe = dict(data)
    for key in ("access_token", "refresh_token"):
        if key in safe and safe[key]:
            value = str(safe[key])
            safe[key] = f"{value[:4]}…{value[-4:]} ({len(value)} chars)"
    return safe


class PinterestClient:
    """Thin, docs-grounded client for the Pinterest API v5."""

    def __init__(self, client_secret=None, token_path=None):
        self.client_id = CLIENT_ID
        # Secret resolution order: explicit arg > env var. Never hardcoded.
        self.client_secret = client_secret or os.environ.get("PINTEREST_CLIENT_SECRET")
        self.token_path = (
            token_path
            or os.environ.get("PINTEREST_TOKEN_PATH")
            or DEFAULT_TOKEN_PATH
        )
        self._tokens = None  # lazy-loaded from the token file

    # ------------------------------------------------------------------
    # OAuth: authorization URL
    # ------------------------------------------------------------------
    def authorization_url(self, redirect_uri, scopes=None, state=None, **extra_params):
        """
        Build the Pinterest OAuth authorization URL.

        Official docs (set-up-authentication-and-authorization):
          GET https://www.pinterest.com/oauth/
            ?client_id=...&redirect_uri=...&response_type=code
            &scope=boards:read,pins:read&state=...

        `redirect_uri` must EXACTLY match a URI registered on the app.
        `scope`: list of scope strings, or a single comma/space-separated string.
        `state`: opaque CSRF token you generate; Pinterest echoes it back.
        """
        if isinstance(scopes, str):
            scope_str = scopes
        else:
            scope_str = ",".join(scopes or DEFAULT_SCOPES)
        params = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": scope_str,
        }
        if state:
            params["state"] = state
        params.update(extra_params)
        return f"{AUTHORIZE_URL}?{urlencode(params)}"

    # ------------------------------------------------------------------
    # OAuth: token exchange / refresh
    # ------------------------------------------------------------------
    def _basic_auth_header(self):
        if not self.client_secret:
            raise PinterestAPIError(
                0,
                None,
                "client_secret is not set — export PINTEREST_CLIENT_SECRET first.",
            )
        raw = f"{self.client_id}:{self.client_secret}".encode("utf-8")
        return "Basic " + base64.b64encode(raw).decode("ascii")

    def _token_request(self, form_data):
        """
        POST form-encoded to the token endpoint with client_secret_basic auth.
        Returns the parsed JSON token response and persists it.
        """
        resp = requests.post(
            TOKEN_URL,
            headers={
                "Authorization": self._basic_auth_header(),
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data=form_data,
            timeout=30,
        )
        data = self._parse_response(resp, TOKEN_URL)
        self._store_tokens(data)
        return data

    def exchange_code(self, code, redirect_uri, continuous_refresh=True):
        """
        Exchange an authorization code for access + refresh tokens.

        Form body (official docs): grant_type=authorization_code, code,
        redirect_uri. `continuous_refresh=true` is REQUIRED for apps created
        before 2025-09-25 and ignored (harmless) for newer apps, so it is
        sent by default.
        """
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
        }
        if continuous_refresh:
            form["continuous_refresh"] = "true"
        data = self._token_request(form)
        print("Token exchange OK:", _redacted_tokens(data))
        return data

    def refresh_access_token(self, refresh_token=None):
        """
        Get a fresh access token (and rotated refresh token).

        Form body (official docs): grant_type=refresh_token, refresh_token.
        Pinterest rotates the refresh token on every refresh — the response
        is persisted, replacing the old one. Must run at least once every
        60 days to keep the chain alive.
        """
        tokens = self._load_tokens()
        rt = refresh_token or (tokens.get("refresh_token") if tokens else None)
        if not rt:
            raise PinterestAPIError(0, None, "No refresh token available.")
        data = self._token_request(
            {"grant_type": "refresh_token", "refresh_token": rt}
        )
        print("Token refresh OK:", _redacted_tokens(data))
        return data

    # ------------------------------------------------------------------
    # Token storage
    # ------------------------------------------------------------------
    def _store_tokens(self, data):
        """Persist token response JSON; stamp local receipt time for expiry math."""
        record = dict(data)
        record["_received_at"] = int(time.time())
        directory = os.path.dirname(self.token_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(self.token_path, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=2)
        try:
            os.chmod(self.token_path, 0o600)
        except OSError:
            pass
        self._tokens = record

    def _load_tokens(self):
        if self._tokens is None:
            try:
                with open(self.token_path, encoding="utf-8") as fh:
                    self._tokens = json.load(fh)
            except (FileNotFoundError, json.JSONDecodeError):
                self._tokens = {}
        return self._tokens

    def access_token_expires_at(self):
        """Unix timestamp when the current access token expires (with leeway)."""
        tokens = self._load_tokens()
        received = tokens.get("_received_at", 0)
        lifetime = int(tokens.get("expires_in", 0) or 0)
        if not received or not lifetime:
            return 0
        return received + lifetime - TOKEN_REFRESH_LEEWAY_SECS

    def ensure_access_token(self):
        """
        Return a valid access token, refreshing automatically when expired.
        Call this before any API request instead of reading tokens directly.
        """
        tokens = self._load_tokens()
        if tokens.get("access_token") and time.time() < self.access_token_expires_at():
            return tokens["access_token"]
        refreshed = self.refresh_access_token()
        return refreshed["access_token"]

    # ------------------------------------------------------------------
    # Low-level HTTP helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _parse_response(resp, url):
        try:
            data = resp.json()
        except ValueError:
            data = None
        if 200 <= resp.status_code < 300:
            return data
        api_code, message = None, resp.text[:500]
        if isinstance(data, dict):
            api_code = data.get("code")
            message = data.get("message", message)
        raise PinterestAPIError(resp.status_code, api_code, f"{url}: {message}")

    def _headers(self):
        return {"Authorization": f"Bearer {self.ensure_access_token()}"}

    def api_get(self, path, params=None):
        resp = requests.get(
            API_BASE + path, headers=self._headers(), params=params, timeout=30
        )
        return self._parse_response(resp, path)

    def api_post(self, path, json_body):
        resp = requests.post(
            API_BASE + path, headers=self._headers(), json=json_body, timeout=60
        )
        return self._parse_response(resp, path)

    # ------------------------------------------------------------------
    # Boards
    # ------------------------------------------------------------------
    def list_boards(self, page_size=25):
        """Yield every board on the account, following bookmark pagination."""
        bookmark = None
        while True:
            params = {"page_size": page_size}
            if bookmark:
                params["bookmark"] = bookmark
            page = self.api_get("/boards", params=params)
            for board in page.get("items", []):
                yield board
            bookmark = page.get("bookmark")
            if not bookmark:
                break

    def get_board_id_by_name(self, name):
        """
        Return the board id for an exact (case-insensitive) board name match.
        Raises PinterestAPIError if no board matches.
        """
        wanted = name.strip().lower()
        for board in self.list_boards():
            if str(board.get("name", "")).strip().lower() == wanted:
                return board["id"]
        raise PinterestAPIError(0, None, f'No board found with name "{name}".')

    # ------------------------------------------------------------------
    # Pins — images (no upload step; per official spec)
    # ------------------------------------------------------------------
    def create_image_pin(
        self,
        board_id,
        title,
        description,
        image_url=None,
        image_path=None,
        link=None,
        alt_text=None,
        board_section_id=None,
    ):
        """
        Create an image pin via POST /v5/pins.

        Provide EITHER image_url (publicly reachable https URL) OR image_path
        (local file, sent as base64 — keep under ~20 MB per Pinterest's
        documented image limit). The v5 spec has no upload/register step for
        images; media_source is {"source_type": "image_url"|"image_base64"}.

        Returns the created pin object (includes its "id").
        """
        if bool(image_url) == bool(image_path):
            raise ValueError("Provide exactly one of image_url or image_path.")
        if image_url:
            media_source = {"source_type": "image_url", "url": image_url}
        else:
            import mimetypes

            content_type, _ = mimetypes.guess_type(image_path)
            # VERIFY: the spec names this field "content_type" on
            # PinMediaSourceImageBase64; confirm against the live API reference
            # after Trial approval (some SDKs show "contentType" instead).
            with open(image_path, "rb") as fh:
                data_b64 = base64.b64encode(fh.read()).decode("ascii")
            media_source = {
                "source_type": "image_base64",
                "data": data_b64,
                "content_type": content_type or "image/jpeg",
            }
        body = {
            "board_id": board_id,
            "title": title[:100],  # v5 limit: 100 chars
            "description": description[:500],  # v5 limit: 500 chars
            "media_source": media_source,
        }
        if link:
            body["link"] = link
        if alt_text:
            body["alt_text"] = alt_text
        if board_section_id:
            body["board_section_id"] = board_section_id
        return self.api_post("/pins", body)

    # ------------------------------------------------------------------
    # Pins — video (register -> upload -> poll -> create)
    # ------------------------------------------------------------------
    def register_media_upload(self, media_type="video"):
        """
        POST /v5/media {"media_type": "video"} — register intent to upload.

        Returns dict with media_id, upload_url, upload_parameters.
        VERIFY: the MediaUploadType enum in the official spec — docs only ever
        show "video" here. If Pinterest later accepts "image", this still works
        by passing media_type="image".
        """
        return self.api_post("/media", {"media_type": media_type})

    def upload_media_file(self, upload_url, upload_parameters, file_path, content_type):
        """
        POST the file to the pre-signed upload_url as multipart/form-data:
        every upload_parameter as a form field + the file as the "file" field.
        (Official docs: "Send the media file's contents as the request's file
        parameter and also include all of the parameters from upload_parameters.")
        """
        filename = os.path.basename(file_path)
        with open(file_path, "rb") as fh:
            resp = requests.post(
                upload_url,
                data=dict(upload_parameters or {}),
                files={"file": (filename, fh, content_type)},
                timeout=300,
            )
        # The S3 endpoint returns 200/201/204 on success with an XML or empty
        # body — anything else is a failed upload.
        if resp.status_code not in (200, 201, 204):
            raise PinterestAPIError(
                resp.status_code, None, f"Media upload failed: {resp.text[:500]}"
            )
        return True

    def get_media_upload(self, media_id):
        """GET /v5/media/{media_id} — status: registered|processing|succeeded|failed."""
        return self.api_get(f"/media/{media_id}")

    def wait_for_media(self, media_id, timeout_secs=600, poll_interval_secs=15):
        """
        Poll until the media status is "succeeded". Returns the final details.
        Raises PinterestAPIError on "failed" or on timeout.
        """
        deadline = time.time() + timeout_secs
        while True:
            details = self.get_media_upload(media_id)
            status = details.get("status")
            if status == "succeeded":
                return details
            if status == "failed":
                raise PinterestAPIError(
                    0, None, f"Media {media_id} processing failed: {details}"
                )
            if time.time() >= deadline:
                raise PinterestAPIError(
                    0, None, f"Timed out waiting for media {media_id} (last: {status})."
                )
            time.sleep(poll_interval_secs)

    def create_video_pin(
        self,
        board_id,
        video_path,
        title,
        description,
        link=None,
        alt_text=None,
        board_section_id=None,
        cover_image_url=None,
        content_type="video/mp4",
        wait_timeout_secs=600,
    ):
        """
        Full video-pin flow: register -> upload -> poll -> POST /v5/pins with
        media_source {"source_type": "video_id", "media_id": ...}.

        Returns the created pin object. In Trial tier the pin is sandbox-only
        (visible to the account owner); the same call produces a public pin
        once the app has Standard access — no code change needed.
        """
        reg = self.register_media_upload(media_type="video")
        media_id = reg["media_id"]
        self.upload_media_file(
            reg["upload_url"], reg.get("upload_parameters"), video_path, content_type
        )
        self.wait_for_media(media_id, timeout_secs=wait_timeout_secs)
        media_source = {"source_type": "video_id", "media_id": media_id}
        if cover_image_url:
            media_source["cover_image_url"] = cover_image_url
        body = {
            "board_id": board_id,
            "title": title[:100],
            "description": description[:500],
            "media_source": media_source,
        }
        if link:
            body["link"] = link
        if alt_text:
            body["alt_text"] = alt_text
        if board_section_id:
            body["board_section_id"] = board_section_id
        return self.api_post("/pins", body)

    # ------------------------------------------------------------------
    # Account
    # ------------------------------------------------------------------
    def get_user_account(self):
        """GET /v5/user_account — profile of the token owner (verify OAuth)."""
        return self.api_get("/user_account")
