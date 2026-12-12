# L'IA pilote OpenCue (serveur MCP)

Grâce au **serveur MCP**, une IA sur cet ordinateur (par exemple **Claude Desktop** ou **Claude Code**) peut lire et programmer votre spectacle : patcher des projecteurs, créer des cues et des effets, installer la scène 3D, attribuer des touches, etc. Vous écrivez ce que vous voulez en phrases normales. Ce que l'IA a le droit de faire, c'est vous qui le décidez dans OpenCue.

Ce n'est pas l'*assistant IA* intégré : là, un modèle local travaille ; ici, un programme d'IA séparé se connecte à OpenCue.

---

## 1. Connecter

1. Ouvrez **Paramètres → Serveur MCP**, activez **Activer le serveur MCP** et cliquez sur **Enregistrer**.
2. **Claude Desktop :** cliquez sur **Configurer**. OpenCue crée un petit fichier avec lequel Claude Desktop installe la connexion. Une seule fois suffit.
3. **Claude Code :** copiez la ligne affichée et exécutez-la une fois dans un terminal. Elle contient votre clé, ne la communiquez pas.

Sans autre autorisation, seul cet ordinateur peut se connecter. Après une mise à jour d'OpenCue, redémarre OpenCue et le programme d'IA une fois.

---

## 2. Depuis un autre appareil

**Sur le même réseau** (un portable avec Claude Code, un second PC avec Claude Desktop) :

1. **Paramètres → Serveur MCP → Réseau :** active **Accessible sur le réseau** et appuie sur **Enregistrer**. S'il manque la règle dans le pare-feu Windows, le bouton en dessous la crée.
2. Sous **Appareils**, ajoutes-en un pour chaque ordinateur et choisis ses droits : **Lecture seule**, **Lire et modifier** ou **Comme ce PC**. Aucun appareil ne peut faire plus que les interrupteurs de permissions.
3. **Claude Code :** **Copier la commande Claude Code** et exécute la ligne dans un terminal sur l'autre ordinateur. **Claude Desktop :** crée le **Fichier pour Claude Desktop**, copie-le sur l'autre ordinateur et installe-le comme extension.

- Chaque appareil a sa propre clé. **Retirer** le bloque immédiatement. La clé de ce PC ne fonctionne jamais depuis le réseau.
- La connexion n'est **pas chiffrée**. Ne l'active que sur un réseau de confiance, pas sur le Wi-Fi d'une salle inconnue. Les adresses venant d'Internet sont refusées.
- Les chemins de fichiers que tu donnes à l'IA sont toujours sur l'ordinateur qui exécute OpenCue.

**Depuis le téléphone, même en déplacement :** utilise **Remote Control** de Claude Code. Lance `claude remote-control` sur l'ordinateur et ouvre la session dans l'application Claude. OpenCue n'a pas besoin d'être accessible sur le réseau pour cela ; l'ordinateur doit être allumé et la session en cours. L'application Claude ne peut pas se connecter directement à OpenCue.

---

## 3. Autorisations

Chaque fonction a son propre interrupteur. Ils sont classés par **domaine**, et dans chaque domaine en trois types :

| Type | Signification |
| --- | --- |
| **Lire** | L'IA voit quelque chose mais ne change rien. |
| **Modifier** | L'IA crée et modifie des éléments. |
| **Critique** | Supprimer, écraser, exécuter des commandes et actions à effet immédiat (sortie DMX, port réseau). |

- Les boutons **Lecture seule**, **Écriture**, **Tout, y compris critique** et **Tout désactiver** ne font que remplir les interrupteurs. Vous pouvez ensuite modifier chacun d'eux.
- À côté de chaque domaine, les boutons **Lire**, **Modifier** et **Critique** commutent tout ce type pour le domaine.
- Dépliez un domaine pour voir chaque fonction.
- Avec une sélection **personnalisée**, les fonctions ajoutées par une mise à jour sont d'abord désactivées.
- N'oubliez pas de cliquer sur **Enregistrer**.

---

## 4. Ce que l'IA peut faire

| Domaine | Exemples |
| --- | --- |
| Spectacles et sauvegardes | enregistrer, ouvrir, sauvegarder, restaurer |
| Projecteurs et groupes | patcher, adresses, groupes, importer et exporter du MVR, construire la vue *Layout* de la sélection |
| Bibliothèque de projecteurs | créer vos propres types de projecteurs |
| Programmeur, variables, cues, effets | créer des ambiances, enregistrer des cues, créer des effets |
| Scripts d'effets | écrire de nouveaux effets et les vérifier d'abord sans projecteurs |
| Musique et timeline | analyser la musique et créer un spectacle lumineux |
| Planning, raccourcis clavier, MIDI, OSC, entrée DMX | par exemple « lancer la cue 1 à 19 h » ou « la touche F6 exécute une commande » |
| Contrôleur DJ | par exemple « mets mes listes de cues sur les keypads de gauche » ; l'IA voit l'affectation et une image de l'appareil |
| Sortie DMX et réglages | Art-Net, sACN, USB, port, langue, couleurs, valeurs par défaut |
| Scène 3D, dispositions et panneaux | construire la scène, orienter les projecteurs, en voir des images, arranger l'écran |
| Chat et notes | listes de contrôle et messages pour vous |
| Suppression de fichiers et corbeille | supprimer des dispositions, scènes, médias, scripts d'effets et plus (*critique*), les restaurer depuis la corbeille |
| Vue d'ensemble et changements en série | vérifier tout le show, lire tous les cues avec leur contenu, renommer beaucoup de cues d'un coup |
| Fichiers depuis Internet | charger un modèle 3D (STL, OBJ), une image, un son, une vidéo ou un GDTF depuis un lien direct (*critique*) ; chercher et charger des projecteurs sur GDTF Share |
| Écrans, flux, MIDI | mettre images et vidéos sur les écrans de la scène 3D, ajouter des flux de caméra, « apprendre » un signal MIDI |

Pour GDTF Share, tu te connectes toi-même une fois dans la bibliothèque de projecteurs ; l'IA ne reçoit jamais le mot de passe. Depuis un lien, elle ne charge que depuis Internet, pas depuis ton réseau, et n'exécute rien.

Elle peut aussi prendre une **image de l'interface** avec n'importe quelle disposition enregistrée, sans changer votre fenêtre.

De la **scène 3D**, elle prend des images depuis n'importe quel point et dans n'importe quelle direction, ou une **vue d'ensemble** : une grille de 3 × 3 cases avec les huit côtés et la vue de dessus. Les projecteurs portent leur numéro et un contour lumineux ; elle choisit la lumière de salle, la brume et la luminosité pour l'image seule, votre scène reste inchangée. Avec les **lignes de visée**, elle voit ce que vise chaque projecteur et reçoit les points touchés.

---

## 5. Modèles

Des modèles tout prêts existent pour les tâches courantes. Dans **Claude Desktop**, ils sont sous le bouton plus, dans *OpenCue* ; dans **Claude Code**, tape `/mcp__opencue__` et choisis.

| Modèle | Ce qui se passe |
| --- | --- |
| Vérifier le show (`check_show`) | cherche erreurs et oublis, ne modifie rien |
| Vue des cues (`cue_overview`) | tous les cues avec leur nom et leur effet |
| Nommer les cues (`name_cues`) | propose des noms et renomme tout après ton accord |
| Show lumière sur la musique (`music_to_cues`) | analyse un morceau et crée des cues sur le timecode |
| Construire la scène 3D (`build_stage`) | à partir de ta description de la salle |
| Ranger l'interface (`tidy_layout`) | propose une disposition plus claire |

Les modèles ne donnent aucun droit supplémentaire.

---

## 6. Ce que l'IA ne peut jamais faire

- Définir des mots de passe, modifier l'accès à distance ou la connexion des contrôleurs, créer des clés d'API.
- Modifier le serveur MCP et ses autorisations.
- Modifier le verrouillage opérateur, l'assistant intégré, les mises à jour, le dossier de données, le démarrage automatique et le pare-feu.
- Désactiver les confirmations avant suppression ou les sauvegardes automatiques.
- Vider la corbeille ou supprimer quelque chose définitivement : ce que l'IA supprime reste 7 jours dans la corbeille.

Quand la console est verrouillée pour un opérateur, l'IA peut seulement lancer et contrôler la lecture.

---

## 7. Pas à pas, fenêtres et questions

Quand vous devez faire quelque chose vous-même (définir un mot de passe, brancher un câble) ou apprendre quelque chose, l'IA peut afficher dans OpenCue une **carte pas à pas** : des étapes numérotées en bas à droite.

- **Montrer** ouvre la page de paramètres, le menu, le guide ou le panneau concerné et fait clignoter l'endroit. Rien n'est cliqué à votre place.
- Un clic sur le texte coche l'étape.
- Faites glisser la carte par son titre pour la déplacer ; **✕** la ferme.
- L'IA peut aussi **ouvrir une fenêtre** (par exemple l'affectation MIDI ou clavier) ou vous poser une **question avec des boutons** dans son propre dialogue et continuer avec votre réponse.

La carte n'apparaît que sur cet ordinateur, pas sur les tablettes connectées.

---

## 8. Sécurité

- Avant sa première modification, OpenCue crée une **sauvegarde** du spectacle (*Fichier → Restaurer une sauvegarde*).
- **Ce que l'IA a fait** liste ses appels. Les 1000 derniers appels y restent, même après un redémarrage.
- **Déconnecter maintenant** arrête immédiatement le serveur.
- Pendant un événement en cours, **Lecture seule** ou **Tout désactiver** est le choix sûr.

---

## 9. Si cela ne fonctionne pas

- **L'IA ne trouve pas OpenCue :** OpenCue est-il lancé ? Le serveur est-il activé et enregistré ?
- **Une fonction manque :** son interrupteur est-il activé ? Redémarrez le programme d'IA après un changement.
- **Claude Code est refusé :** après **Générer une nouvelle clé**, la ligne doit être exécutée à nouveau.

---

## 10. Exemples

- « Patche 8 PAR LED à partir de l'adresse 1 et crée cinq ambiances de couleur en cues. »
- « Écris un effet où un point blanc court sur les projecteurs et mets-le sur le groupe 1. »
- « Lance la liste de cues Accueil tous les jours à 19 h. »
- « Mets le blackout sur la touche F9. »
- « Montre-moi où définir le mot de passe de l'accès à distance. »
- « Donne des noms parlants à tous les cues de l'acte 1. »
- « Charge ce praticable en STL depuis ce lien et place-le au fond de la scène. »
