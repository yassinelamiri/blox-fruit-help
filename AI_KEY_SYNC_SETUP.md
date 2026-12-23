# Synchronisation privée des clés IA avec Google

Le site reste statique : il ne possède pas de serveur de comptes. Pour retrouver les clés des fournisseurs IA configurés dans le sélecteur sur un autre appareil connecté au même compte Google, la page les synchronise dans le dossier privé `appDataFolder` de Google Drive. Les clés ne sont pas envoyées à Cloudflare, GitHub ni intégrées au site. Elles sont envoyées à l’entreprise choisie uniquement pour charger son catalogue de modèles et envoyer une question.

## Configuration unique du site

1. Dans Google Cloud Console, crée ou sélectionne un projet et active **Google Drive API**.
2. Configure l’écran de consentement OAuth. Pour commencer, choisis **External** et ajoute ton adresse Google dans les utilisateurs de test.
3. Crée un identifiant **OAuth client ID → Web application**. Ce client ID est public; ne crée pas et ne publie pas de secret client pour la page Web.
4. Ajoute comme origine JavaScript autorisée `https://yassinelamiri.github.io` (origine seulement, sans chemin). Ajoute aussi l’origine de prévisualisation uniquement si tu testes depuis celle-ci.
5. Copie l’identifiant client se terminant par `.apps.googleusercontent.com` dans `googleOAuthClientId` du fichier `admin-sync-config.json`, puis publie ce changement sur GitHub Pages.
6. Dans l’onglet **IA**, clique **Associer mon compte Google** et choisis le compte. Au premier lien, une clé déjà enregistrée sur cet appareil est migrée vers l’espace privé de ce compte.

Une fois configurée, chaque clé enregistrée ou effacée est synchronisée automatiquement avec le compte associé. Sur un nouvel appareil ou après rechargement du site, clique de nouveau sur **Associer mon compte Google** pour autoriser l’accès et restaurer les clés. La connexion Google ne change pas la clé API elle-même : tu peux la remplacer avec **Enregistrer la clé**.

Dans l’onglet **IA**, choisis une entreprise puis enregistre sa clé. Le menu **Modèle** se remplit à partir du catalogue API disponible pour cette clé; aucun identifiant de modèle n’est saisi à la main. Les listes et modèles retournés dépendent des droits du compte. Si la connexion directe du fournisseur est bloquée par CORS, le site ne peut pas charger ce catalogue depuis le navigateur.

Si Google affiche un avertissement d’application non vérifiée, garde le projet en mode test et ajoute ton compte Google aux testeurs. Pour rendre l’application utilisable publiquement sans avertissement, Google peut exiger la vérification de l’application en raison de l’accès OAuth à Drive.

Sans identifiant OAuth configuré, les fournisseurs IA continuent de fonctionner avec les clés enregistrées localement sur cet appareil; seule la synchronisation inter-appareils reste inactive.
