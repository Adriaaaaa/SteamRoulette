import requests
import logging

logger = logging.getLogger("SteamRoulette")


class SteamAPI:
    BASE_URL = "https://api.steampowered.com"
    STORE_URL = "https://store.steampowered.com/api"
    CDN_URL = "https://cdn.akamai.steamstatic.com/steam/apps"

    def __init__(self, api_key, steam_id=""):
        self.api_key = api_key
        self.steam_id = steam_id
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})

    def test_connection(self):
        """Test API key and Steam ID validity by fetching owned games."""
        try:
            games = self.get_owned_games()
            return True, f"{len(games)} jeux trouvés"
        except requests.HTTPError as e:
            if e.response.status_code == 403:
                return False, "Clé API invalide"
            return False, f"Erreur HTTP: {e.response.status_code}"
        except ValueError as e:
            return False, str(e)
        except Exception as e:
            return False, f"Erreur de connexion: {e}"

    def get_owned_games(self):
        """Fetch all owned games with app info and playtime."""
        url = f"{self.BASE_URL}/IPlayerService/GetOwnedGames/v1/"
        params = {
            "key": self.api_key,
            "steamid": self.steam_id,
            "include_appinfo": 1,
            "include_played_free_games": 1,
            "format": "json",
        }
        resp = self.session.get(url, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        response = data.get("response", {})
        games = response.get("games", [])
        if not games and "game_count" not in response:
            raise ValueError(
                "Profil Steam privé ou Steam ID invalide. "
                "Vérifiez que votre profil et vos détails de jeu sont publics."
            )
        return games

    def get_app_details(self, appid):
        """Fetch genres and categories from Steam Store API."""
        url = f"{self.STORE_URL}/appdetails"
        params = {"appids": str(appid), "l": "french"}
        resp = self.session.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        app_data = data.get(str(appid), {})
        if app_data.get("success"):
            details = app_data.get("data", {})
            genres = [g["description"] for g in details.get("genres", [])]
            categories = [c["description"] for c in details.get("categories", [])]
            short_description = details.get("short_description", "")
            return {"genres": genres, "categories": categories, "short_description": short_description}
        return None

    def get_community_tags(self, appid):
        """Fetch community tags from SteamSpy (sorted by vote count)."""
        url = "https://steamspy.com/api.php"
        params = {"request": "appdetails", "appid": str(appid)}
        resp = self.session.get(url, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        tags = data.get("tags", {})
        # Tri par nombre de votes, du plus populaire au moins populaire
        return [tag for tag, _ in sorted(tags.items(), key=lambda x: x[1], reverse=True)]

    def resolve_vanity_url(self, vanity_name):
        """Resolve a Steam custom URL name to a Steam64 ID."""
        url = f"{self.BASE_URL}/ISteamUser/ResolveVanityURL/v1/"
        params = {"key": self.api_key, "vanityurl": vanity_name}
        resp = self.session.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        response = data.get("response", {})
        if response.get("success") == 1:
            return response.get("steamid")
        return None

    def get_header_image_url(self, appid):
        """Get the URL for a game's header image (460x215)."""
        return f"{self.CDN_URL}/{appid}/header.jpg"

    def get_review_summary(self, appid):
        """Fetch review summary (score description, positive/negative counts)."""
        url = f"https://store.steampowered.com/appreviews/{appid}"
        params = {"json": 1, "language": "all", "purchase_type": "all"}
        resp = self.session.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        summary = data.get("query_summary", {})
        if summary:
            return {
                "review_score_desc": summary.get("review_score_desc", ""),
                "total_positive": summary.get("total_positive", 0),
                "total_negative": summary.get("total_negative", 0),
                "total_reviews": summary.get("total_reviews", 0),
            }
        return None

    def download_image(self, appid):
        """Download a game's header image bytes."""
        url = self.get_header_image_url(appid)
        resp = self.session.get(url, timeout=10)
        resp.raise_for_status()
        return resp.content
