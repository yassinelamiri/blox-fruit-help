# Synchroniser les modifications Admin sur tous les appareils

Le site GitHub Pages est statique : `localStorage` seul ne peut pas partager des modifications. Le petit Cloudflare Worker de `admin-sync/` sert de stockage commun. Le Wiki, les combos et le skill tree IA sont publics en lecture; les écritures sont protégées par le code Admin existant, conservé uniquement comme secret Cloudflare et saisi par l'admin à chaque nouvelle session.

## Configuration unique

1. Crée un compte Cloudflare gratuit et installe Node.js.
2. Dans le tableau de bord Cloudflare, ouvre **Workers & Pages → KV**, crée un namespace nommé `BFH_STATE`, puis copie son identifiant.
3. Remplace `REPLACE_WITH_YOUR_KV_NAMESPACE_ID` par cet identifiant dans `admin-sync/wrangler.toml`.
4. Ouvre un terminal dans `admin-sync/`, puis exécute `npx wrangler login`.
5. Configure le code Admin côté serveur : `npx wrangler secret put ADMIN_CODE`, puis saisis le code Admin actuel en respectant exactement sa casse dans le terminal Cloudflare.
6. Déploie le Worker : `npx wrangler deploy`. Note l'URL `https://...workers.dev` fournie.
7. Dans `admin-sync-config.json`, renseigne cette URL dans `workerUrl`, puis publie le changement sur GitHub.

Si le Worker est déjà déployé, redéploie aussi sa nouvelle version depuis `admin-sync/` avec `npx wrangler deploy` : cette version ajoute l’endpoint partagé `skill-tree`. Le code Admin reste le même secret Cloudflare.

Après le déploiement, dans chaque appareil admin, entre le même code dans Paramètres → Accès administrateur. Les données sont lues depuis le Worker et chaque ajout, modification ou suppression est envoyé au stockage commun. Les visiteurs n'ont ni clé API ni compte Cloudflare.

Sans URL Worker configurée, le site reste en mode local et l'interface Admin l'indique; il ne prétend pas synchroniser les modifications. Ne remplace jamais le secret serveur par une clé de stockage publique.
