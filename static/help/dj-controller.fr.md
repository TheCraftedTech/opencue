# Contrôleur DJ (Hercules DJ Console RMX)

La **Hercules DJ Console RMX** (première version) peut servir de pupitre pour le show : les touches lancent des cues, les faders règlent les listes de cues et le master, les molettes bougent les projecteurs et les lampes des touches montrent ce qui tourne.

## Brancher

Branchez le contrôleur en USB sur l'ordinateur qui exécute OpenCue. **Aucun pilote n'est nécessaire.** Ouvrez **Contrôles → Contrôleur DJ...**. *Connecté* apparaît en haut dès que l'appareil est trouvé.

Mieux vaut fermer les autres logiciels DJ : ils peuvent occuper l'appareil ou réagir aux mêmes touches.

## Savoir à quoi sert quoi

- **Fonctions sur l'image** inscrit sur chaque élément ce qu'il fait.
- Sous l'image, **Dernier actionné** : bougez un élément et vous voyez son nom, sa position en pour cent et la commande.
- À droite, toute l'**affectation**, triée par platine A, centre et platine B et par type, avec recherche. Pointez une ligne et l'élément est marqué sur l'image.
- **Cliquez sur un élément** (image ou liste) pour ouvrir sa commande.
- **Choisir sur l'appareil** : ce que vous touchez est sélectionné à droite et ne déclenche **rien**.
- **Essayer** exécute l'affectation tout de suite, même sans appareil. **Tester les voyants** allume les 15 lampes deux secondes.

## En panneau : voir et piloter

**Ajouter un panneau → Saisie → Contrôleur DJ** place l'appareil en image dans l'interface. Chaque élément indique ce qu'il fait et se pilote directement, **même sans appareil branché** (aussi sur tablette). L'affectation ne s'y modifie pas.

- Cliquez les **touches** ; maintenir agit comme sur l'appareil (par exemple *Blackout, maintenir*).
- Glissez les **boutons rotatifs** ou tournez-les à la molette, glissez les **faders** ou cliquez à l'endroit voulu, glissez les **molettes** en cercle.
- Les boutons du haut changent de **mode**. Les éléments libres sont pâles ; en bas s'affiche la commande complète de l'élément sous la souris.
- Quand c'est possible, les faders montrent la vraie valeur de la console (master, listes de cues, intensité).

## Modes

Un mode est une affectation complète. Il y en a deux fixes et autant de modes personnels que vous voulez.

- **Programmer** : régler la lumière.
- **Jouer** : conduire le show terminé.
- **Nouveau …** crée une copie du mode actuel sous votre propre nom. *Renommer …* et *Supprimer …* concernent vos modes.
- **Affectation par défaut...** rétablit l'état livré d'un mode fixe.

**Changer :** en haut de la fenêtre, sur l'appareil avec **Beat Lock** (gauche ou droit : alterne entre Programmer et Jouer ; vos propres modes viennent ensuite ; les lampes sont allumées hors de Programmer) ou en ligne de commande avec `DJ Program`, `DJ Play`, `DJ "Mon mode"`, `DJ Next`.

Les modes sont aussi dans le **gestionnaire de fichiers**, sous *Contrôleur DJ* : ouvrir (choisir), renommer, copier, télécharger, envoyer, supprimer (corbeille).

## D'origine : identique dans les deux modes

| Élément | Effet |
|---|---|
| Play | Go de la liste de cues (platine A = liste 1, platine B = liste 2) ; lampe allumée quand elle tourne |
| Cue | Pause / reprise (lampe allumée en pause) |
| Stop | Arrêter le fondu et les effets |
| Précédent / suivant | cue précédent / Go |
| Cue Select | Choisir la liste de cues |
| Load Deck | au cue 1 de la liste |
| Vol. platine A / B | Fader de la liste 1 / 2 |
| Vol. Main | Grand master |
| Sync | Taper le tempo |
| Pitch A | Tempo de 60 à 180 BPM |
| Scratch | Blackout (avec lampe) |
| Beat Lock A / B | Changer de mode (Programmer ↔ Jouer) |

## D'origine : Programmer

Tout agit sur les projecteurs **sélectionnés**.

| Élément | Effet |
|---|---|
| Molette A / B | Pan / tilt |
| Treble, Medium, Bass (platine A) | Mélanger la couleur : rouge, vert, bleu. À gauche éteint, à droite à fond |
| Treble, Medium, Bass (platine B) | Focus, prisme, frost |
| Gain A / B | Dimmer / gobo |
| Crossfader | Zoom |
| Keypad 1–6 (A) | Sélectionner le groupe 1 à 6 |
| Keypad 1–6 (B) | Rouge, vert, bleu, blanc, ambre, magenta |
| Kill (A) | Dimmer 100 %, 50 %, 0 % |
| Kill (B) | Jaune, cyan, effets coupés |
| Source 1 / 2 | Clear / tout allumé |
| Pitch Reset A / B | Tempo automatique / pan et tilt au centre |
| Up / Down | Dimmer +10 / −10 |
| Left / Right | projecteur précédent / suivant |

## D'origine : Jouer

| Élément | Effet |
|---|---|
| Keypad 1–6 (A) | Listes de cues 3 à 8 : lancer ou cue suivant |
| Treble, Medium, Bass (platine A) | Faders des listes 3, 4, 5 |
| Treble, Medium, Bass (platine B) | Faders des listes 6, 7, 8 |
| Keypad 1–6 (B) | Cue 1 à 6 de la liste choisie |
| Kill Treble / Medium (A) | Clear / effets coupés |
| Kill Treble / Medium (B) | tout à 100 % / 0 % |
| Kill Bass (A, B) | noir tant qu'on appuie |
| Source 1 | Clear |
| Pitch Reset A | Tempo automatique |
| Up / Down / Left | Timecode lecture / arrêt / pause |

## Affecter soi-même

Chaque élément exécute une commande de la **ligne de commande**. Tout ce qu'on peut y taper fonctionne ici (voir la *Référence des commandes*). *Insérer un modèle …* remplit les commandes courantes.

- Les **touches** ont les types *Touche*, *Interrupteur* (deux commandes en alternance), *Maintenir* (une commande à l'appui, une au relâchement), *Double-clic* et *Appui long*.
- **Faders et boutons** mettent leur valeur dans `{value}`. **Toute la course** va de *de* à *à* (normalement 0 à 100) : à gauche 0 %, au milieu 50 %, à droite 100 %, par pas de 0,5.
- Les **molettes** mettent leurs pas dans `{delta}`, avec signe : `Pan {delta}`.
- Un bouton peut utiliser la position d'**autres boutons** : `Color {a.high} {a.mid} {a.bass}` (`a.` = platine A, `b.` = platine B, `m.` = centre).
- **Pickup** : le fader n'agit qu'une fois la valeur actuelle atteinte, rien ne saute.
- **Le voyant s'allume quand** : 15 touches ont une lampe (Scratch et par platine Play, Cue, Cue Select, Source, Sync, Beat Lock, Pitch Reset).
- **Libellé :** sous la commande, nommez vous-même ce qu'affiche l'élément (par exemple *Refrain*). Vide = tiré de la commande. Vos textes ont un fond bleu.

## Emporter sur un autre ordinateur

**Exporter …** enregistre le mode affiché dans un petit fichier. **Importer …** l'ajoute sur l'autre ordinateur comme mode et le choisit. Rien n'est écrasé. Les modes appartiennent au logiciel, pas au show ; la *sauvegarde* du gestionnaire de fichiers les contient. *Exporter le show …* peut aussi les mettre dans le paquet : ouvrez-y **Contrôleur DJ (affectations)** et choisissez les modes (désactivé par défaut).

## Laisser l'IA affecter

Avec le **serveur MCP** (guide *MCP*), une IA peut regarder le contrôleur (liste des éléments et image), affecter des commandes, créer et changer des modes. Exemple : « Mets mes six listes de cues sur les keypads de gauche. »

## Bon à savoir

- Les boutons **Mic Vol.** et **Phones Vol.** sont purement analogiques et n'envoient rien.
- **Effacer et écraser sont bloqués depuis l'appareil**, pour qu'une touche frappée par erreur ne détruise rien.
- Le contrôleur est branché sur l'ordinateur principal. On peut aussi affecter depuis une tablette ou un second ordinateur.

## Si rien n'arrive

1. *Contrôleur activé* est-il activé ?
2. Fermez les autres logiciels DJ et rebranchez l'appareil, de préférence directement sur l'ordinateur.
3. *Choisir sur l'appareil* est-il activé ? Alors rien n'est déclenché, c'est voulu.
4. En mode Programmer, boutons et molettes n'agissent que si des projecteurs **sélectionnés** ont cette propriété.
