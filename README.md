# Steam Roulette 🎲

Un petit utilitaire Windows qui pioche un jeu au hasard dans ta bibliothèque Steam.

---

## Partager l'application (mode simplifié)

> Aucune installation de Python requise — il suffit de partager le dossier et de lancer l'exe.

1. **Zippe le dossier** `dist/SteamRoulette/` et envoie-le à ton ami
2. Il dézippe où il veut (ex: `C:\Apps\SteamRoulette\`)
3. Il double-clique sur **SteamRoulette.exe**
4. Au premier lancement, l'app s'ouvre sur l'onglet **Paramètres** :
   - Colle une **clé API Steam** (voir section ci-dessous)
   - Entre son **Steam ID** ou l'URL de son profil
   - Clique **Sauvegarder et connecter**
5. C'est tout — les données sont sauvegardées dans un dossier `data/` créé à côté de l'exe

> ⚠️ Le profil Steam doit être **public** (Paramètres de confidentialité → Détails du jeu → Public).

---

## Fonctionnalités

- **Roulette** : propose un jeu aléatoire avec animation
- **Filtres par tags** : filtre par genre (Action, RPG, Aventure…)
- **Liste d'ignorés** : dis « Non » à un jeu et il ne reviendra plus
- **Gestion des ignorés** : retire des jeux de la liste à tout moment
- **Lancement rapide** : lance le jeu directement depuis l'app via Steam

---

## Prérequis

- **Python 3.8+** installé et dans le PATH
- Un **compte Steam** avec profil public (au moins les détails de jeu)

## Installation

```bash
cd E:\Projets\SteamRoulette
pip install -r requirements.txt
```

## Obtenir une clé API Steam

1. Connecte-toi sur Steam dans ton navigateur
2. Va sur **https://steamcommunity.com/dev/apikey**
3. Entre un nom de domaine (n'importe quoi, ex: `localhost`)
4. Copie la clé générée — tu la colleras dans l'app

## Trouver ton Steam ID

Plusieurs options :

- **Steam64 ID** (17 chiffres) : va sur ton profil Steam, l'URL contient `/profiles/7656119800XXXXXXX`
- **URL personnalisée** : si ton profil est `steamcommunity.com/id/MonPseudo`, entre juste `MonPseudo`
- **Lien complet** : colle l'URL entière de ton profil, l'app se débrouille

> ⚠️ Ton profil doit être **public** (au moins la section « Détails du jeu »).
> Va dans Steam → Profil → Modifier le profil → Paramètres de confidentialité.

## Utilisation

### Lancer l'application

```bash
python main.py
```

Ou double-clique sur **SteamRoulette.bat** (lance sans fenêtre console).

### Premier lancement

1. L'app s'ouvre sur l'onglet **Paramètres**
2. Colle ta **clé API Steam**
3. Entre ton **Steam ID** (ou URL de profil, ou nom personnalisé)
4. Clique **Sauvegarder et connecter** → tes jeux se chargent automatiquement
5. Clique **Récupérer les tags** pour charger les genres de chaque jeu (prend quelques minutes la première fois, tout est mis en cache)

### Roulette

1. Va dans l'onglet **Roulette**
2. Clique **Lancer la roulette !**
3. Un jeu apparaît avec son image, son temps de jeu et ses tags
4. Choisis :
   - 🎮 **Jouer** → lance le jeu via Steam
   - 🔄 **Autre jeu** → tire un autre jeu
   - 🚫 **Ignorer** → ajoute le jeu aux ignorés + tire un autre

### Filtrer par tags

1. Va dans l'onglet **Filtres**
2. Coche les genres qui t'intéressent (ex: RPG, Action)
3. Seuls les jeux ayant au moins un tag coché seront proposés
4. Si aucun tag n'est coché, tous les jeux sont éligibles

### Gérer les ignorés

1. Va dans l'onglet **Ignorés**
2. Clique **Retirer** à côté d'un jeu pour le remettre dans la rotation

## Raccourci bureau

Pour lancer depuis le bureau :
1. Fais un clic droit sur **SteamRoulette.bat** → **Envoyer vers** → **Bureau (créer un raccourci)**
2. Ou crée un raccourci manuellement pointant vers `pythonw E:\Projets\SteamRoulette\main.py`

## Structure des données

Les données sont stockées dans le dossier `data/` (créé automatiquement, ignoré par git) :

| Fichier | Contenu |
|---------|---------|
| `config.json` | Clé API et Steam ID |
| `games_cache.json` | Liste des jeux avec genres |
| `ignored.json` | Liste des appid ignorés |
| `images/` | Cache des images de jeux |

## Dépendances

- `requests` — appels API Steam
- `Pillow` — affichage des images de jeux (optionnel : l'app fonctionne sans, mais sans images)
