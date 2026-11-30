# Aura Inventory

Site vitrine commercial pour **Aura_logiciel_inventoryversion1**. Le front-end statique reste sans dependance ni compilation ; le service prive optionnel d'achat et d'activation necessite Python, PostgreSQL et Redis. Interface responsive en francais et anglais, sans police distante ni service de suivi.

## Consultation locale

Double-cliquer sur [Lancer Aura.bat](Lancer%20Aura.bat) pour demarrer le serveur local et ouvrir automatiquement le site dans le navigateur. Le serveur tourne dans une fenetre reduite; fermez cette fenetre pour l'arreter. Python doit etre installe.

Pour demarrer manuellement, executer depuis ce dossier :

```powershell
python -m http.server 8080 --bind 127.0.0.1
```

Puis ouvrir `http://127.0.0.1:8080`. Ne jamais publier le dossier de travail entier : il contient maintenant le code du service prive et peut contenir son environnement. Exporter uniquement les fichiers publics avec `python tools\export_public.py --output C:\Aura-public`, vers un dossier neuf situe hors du projet.

## Remplacer le logo

Le site utilise le meme fichier [assets/img/logo.png](assets/img/logo.png) dans l'en-tete et le pied de page de toutes les pages, l'apercu du tableau de bord et l'onglet du navigateur. L'image actuelle provient du dossier `assets\images` du logiciel fourni.

Pour utiliser votre propre logo :

1. Exporter votre logo au format PNG (de preference avec un fond transparent et peu de marge autour du dessin).
2. Remplacer [assets/img/logo.png](assets/img/logo.png) par cette image, en conservant exactement le nom `logo.png`. Renommer un fichier JPG en PNG ne convertit pas son format. Le fichier vide `logo.png.txt` n'est pas utilise.
3. Recharger le navigateur avec `Ctrl+F5`. Apres publication, transferer aussi le nouveau fichier sur l'hebergement. L'icone de l'onglet peut necessiter de fermer puis rouvrir l'onglet pour actualiser son cache.

L'image est affichee entierement, sans recadrage ni deformation. Aucun televersement public ni stockage dans le navigateur n'est necessaire : le changement est enregistre dans les fichiers du site pour tous les visiteurs.

## Pages et fonctionnement

### Nouveau service d'achat et d'activation

Le projet inclut maintenant un service Python separe dans `license_service`, une page [Cle et activation](activate.html), des outils de publication et l'integration des nouvelles licences dans le logiciel situe dans `C:\Fichier laptop saute\Aura_logociel_inventory version1`.

- Paiement unique Stripe Checkout, sans abonnement automatique. PayPal, Natcom, Digicel et Moneris ne sont **pas** integres a ce parcours.
- Une cle aleatoire derivee cryptographiquement par commande, un seul poste par cle et un bail Ed25519 de **trois jours exactement**. Les licences perpetuelles version 1 restent acceptees.
- Renouvellement **manuel** dans Aura : Aide > Licence et activation, saisir la meme cle puis Activer / renouveler en ligne. La cle n'est pas conservee par l'application. La connexion Internet seule ne renouvelle rien.
- La livraison exige un webhook Stripe signe et un paiement confirme pour le prix configure cote serveur. Une page de retour seule ne livre jamais de cle. Le client HTTPS verifie les certificats avec un trousseau de confiance `certifi`, a maintenir a jour dans les nouvelles versions.
- Remboursement, meme partiel, ou contestation : aucun nouveau bail. Un bail deja emis reste utilisable jusqu'a son expiration (au plus trois jours).
- Aucune securite absolue : le controle local et l'horloge peuvent etre modifies par un administrateur du poste. Aucune garantie « 100 % securisee » n'est fournie.

**Etat local :** API et integration preparees, ventes desactivees, aucun compte marchand utilise, aucun installateur signe produit ou publie. Voir les procedures de [deploiement et construction](#deploiement-du-service-et-des-installateurs) ci-dessous.

- [Accueil](index.html) : positionnement, cas d'usage, transparence sur Aura et FAQ. Le visuel du tableau de bord reste une illustration, pas une capture du logiciel.
- [Fonctionnalites](features.html) : domaines a confirmer lors d'une demonstration.
- [Offres](pricing.html) : licence, abonnement et accompagnement sur devis, sans prix inventes.
- [Achat et activation](buy.html) : demande par e-mail et acces au nouveau parcours, desactive par defaut.
- [Contact](contact.html) : demande de demonstration avec nom, e-mail, pays, entreprise facultative et message.
- [Ressources](download.html) : CSV, PDF et installateurs ajoutes seulement apres publication explicite avec leurs empreintes.
- [Confidentialite](legal/privacy.html) et [conditions](legal/terms.html) : fonctionnement actuel et informations legales restant a fournir.
- [Projet de contrat de vente](legal/sales-contract.html) : fiche précontractuelle détaillée, imprimable, avec mentions à compléter ; aucun achat n'est ouvert.

La langue est transmise entre les pages via `?lang=en`, sans cookie ni stockage local. La page d'accueil reunit les sections cas d'usage et A propos. Les liens profonds `buy.html?plan=licence`, `buy.html?plan=abonnement`, `buy.html?plan=accompagnement` et `contact.html?topic=demo` preselectionnent le sujet. Le francais est disponible sans JavaScript ; un menu de secours et le contact direct restent accessibles, mais les formulaires et la traduction necessitent JavaScript. Les formulaires restent masques si le script ne fonctionne pas, afin d'eviter une soumission HTML par defaut qui exposerait les champs dans l'URL.

Les formulaires valident les champs puis ouvrent un brouillon dans la messagerie via `mailto:`. **Aucun envoi serveur, paiement, compte client ou commande n'est realise.** L'utilisateur doit envoyer lui-meme son e-mail. Le destinataire confirme est `auberjustem0@gmail.com`, configure dans [main.js](assets/js/main.js) et affiche sur les pages commerciales et legales. Si la messagerie ne s'ouvre pas, utiliser cette adresse dans un webmail.

Le [guide d'utilisation](assets/aura-guide-utilisation.pdf) est une copie du fichier `GUIDE_UTILISATEUR_AURA.pdf` fourni avec le logiciel. Pour le mettre a jour, remplacer `assets/aura-guide-utilisation.pdf` par la nouvelle edition PDF et publier ce fichier avec le site. Le document reste en francais meme lorsque l'interface du site est en anglais. Il est distinct du modele CSV et ne constitue pas un installateur.

L'ancien dossier appele `index.html`, contenant seulement un fichier texte vide, est preserve dans [components/ancien-index](components/ancien-index). Les autres anciens fichiers `.txt` vides sont conserves sans etre utilises.

## Deploiement du service et des installateurs

### 1. Secrets, domaine et donnees

Choisir un serveur prive avec PostgreSQL, Redis et un reverse proxy HTTPS. Le site et l'API doivent etre accessibles sur **la meme origine** ; `/api/` est redirige vers le service prive. Ne jamais heberger les secrets, la cle privee ou le logiciel source dans la racine publique.

Configurer les variables de `license_service\.env.example` dans le gestionnaire de secrets du serveur. Ce fichier est un modele, pas un fichier charge automatiquement. En local, definir les variables dans PowerShell via `$env:NOM = 'valeur'`. Ne pas mettre de vraies valeurs dans le modele.

- `AURA_SITE_URL` : origine HTTPS sans chemin ni barre finale, par exemple votre domaine officiel.
- `AURA_DATABASE_URL` : URL PostgreSQL avec le pilote `postgresql+psycopg`.
- `AURA_RATE_STORAGE` : Redis prive (authentification/TLS selon l'hebergement), jamais `memory://` en production.
- `AURA_ISSUANCE_SECRET` : generer **32 octets aleatoires** avec `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Conserver ce secret durablement : il permet de restituer les cles des commandes payees. Une modification change les cles derivees ; ne pas le renouveler sans migration.
- `AURA_SIGNING_KEY_PATH` et `AURA_SIGNING_KEY_PASSWORD` : chemin d'une cle privee Ed25519 chiffree, situee hors des dossiers publics, et son mot de passe. Permissions reservees au compte du service. Sauvegardes chiffrees du secret d'emission, de la cle et de PostgreSQL indispensables.

Utiliser l'outil existant du **logiciel**, pas le site, pour creer une nouvelle paire de cles sur un poste editeur :

```powershell
Set-Location 'C:\Fichier laptop saute\Aura_logociel_inventory version1'
.\.venv\Scripts\python.exe tools\license_admin.py keygen --private-key C:\Aura-secrets\online.private.pem --public-keys C:\Aura-secrets\online-public\public_keys.json
```

Le mot de passe est demande sans affichage. Le serveur recoit uniquement la cle privee chiffree et son mot de passe via le gestionnaire de secrets. Les applications recoivent uniquement le trousseau public. **Fusionner** les nouvelles cles publiques avec le trousseau existant sans supprimer les anciennes, pour conserver les licences perpetuelles. Ne jamais generer une nouvelle cle a chaque demarrage ou embarquer la cle privee dans un installateur.

### 2. Stripe Checkout et exploitation

Configurer un compte Stripe, un **prix unique de paiement ponctuel** et Stripe Tax (inscriptions fiscales applicables). Le total et les taxes sont determines par Stripe ; aucun tarif n'est invente dans le navigateur. Fournir `AURA_STRIPE_SECRET_KEY`, `AURA_STRIPE_PRICE_ID` et le secret du webhook `AURA_STRIPE_WEBHOOK_SECRET`. Le service exige la collecte d'adresse de facturation et active Stripe Tax. Valider l'offre, les pays admis, la fiscalite et les textes contractuels avant de permettre les ventes.

Creer un webhook HTTPS `/api/stripe/webhook` pour :

- `checkout.session.completed`
- `checkout.session.async_payment_succeeded`
- `charge.refunded`
- `charge.dispute.created`

Stripe doit pouvoir reessayer les livraisons en erreur. Les remboursements et contestations bloquent definitivement les renouvellements ; une resolution favorable ne retablit pas automatiquement la licence. Configurer la surveillance des erreurs et le rapprochement des commandes/paiements, notamment en cas d'echec definitif des webhooks. Ne jamais enregistrer les corps d'activation, cles, recus ou secrets dans les journaux.

Depuis la racine du site, avec les variables deja chargees :

```powershell
python -m venv license_service\.venv
.\license_service\.venv\Scripts\python.exe -m pip install -r license_service\requirements.txt
.\license_service\.venv\Scripts\python.exe -m flask --app license_service.app:create_app init-db
.\license_service\.venv\Scripts\waitress-serve.exe --listen=127.0.0.1:8091 --call license_service.app:create_app
```

Pour Linux, utiliser les executables correspondants de l'environnement virtuel ou `python -m flask` / l'entree `waitress-serve` apres activation de cet environnement. Utiliser un gestionnaire de services pour le redemarrage et le chargement des secrets. Ne pas lancer Flask en mode debug.

Adapter `license_service\nginx.conf.example` au virtual host HTTPS. Le service fait confiance a **un seul proxy** pour l'adresse IP des limites de debit ; ne jamais exposer le port WSGI au public. Le proxy doit remplacer `X-Forwarded-For` par l'IP directe, et non conserver une valeur fournie par le client. Verifier `/api/health` et le fonctionnement de Redis.

Les tables sont creees par `init-db` ; toute evolution ulterieure du schema necessitera une migration, pas une suppression des donnees.

Commandes d'assistance (acces serveur reserve a l'editeur, apres verification de l'identite du client et de son paiement) :

```powershell
python -m flask --app license_service.app:create_app manage-license --order-id IDENTIFIANT --action show-key
python -m flask --app license_service.app:create_app manage-license --order-id IDENTIFIANT --action reset-device
python -m flask --app license_service.app:create_app manage-license --order-id IDENTIFIANT --action revoke
```

La restitution affiche une cle sensible : ne pas copier sa sortie dans un ticket public. Apres remplacement d'un appareil, un ancien bail peut encore fonctionner pendant trois jours. Il n'y a pas de portail client ni d'envoi automatique d'e-mail : la cle est restituee dans l'onglet d'achat apres confirmation serveur. Le recu est en `sessionStorage`, pas dans l'URL ; fermer l'onglet peut imposer une restitution manuelle par l'assistance. Prevoir un delai de conservation, une procedure de suppression et la livraison des documents contractuels avant ouverture.

### 3. Construction native et publication

Sur **chaque systeme cible**, installer les dependances du logiciel puis executer son constructeur avec le meme trousseau public fusionne :

```powershell
python tools\build_release.py --version 1.0.0 --public-keys C:\Aura-secrets\public_keys.json --activation-url https://VOTRE_DOMAINE/api/activate --output C:\Aura-releases
```

Adapter uniquement les chemins au poste de compilation. Windows x64 exige Inno Setup 6 ; macOS exige un Mac Intel ou Apple Silicon pour la cible correspondante ; Linux x64 exige `dpkg-deb` pour Debian/Ubuntu. Les autres architectures ne sont pas prises en charge par ce constructeur. Il ne s'agit pas d'une compilation croisee depuis Windows.

Signer les executables et l'installateur Windows avec un certificat Authenticode et un horodatage ; sur macOS fournir les identites Developer ID Application et Installer avec `--mac-app-sign-identity` et `--mac-installer-sign-identity`, puis notariser et agrafer le paquet. Pour Linux, utiliser une signature detachee ou un depot de paquets signe et publier la cle de verification par un canal fiable. Une empreinte seule ne prouve pas l'identite de l'editeur.

Les empreintes du constructeur sont calculees avant une eventuelle signature ulterieure : recalculer **apres toutes les signatures/notarisation**. Tester installation, desinstallation, conservation des donnees, ouverture sans Python installe, ancienne licence, paiement Stripe de test, nouvelle activation, expiration exacte a 72 h, renouvellement, deuxieme poste refuse, remboursement et horloge incorrecte.

Reunir les paquets signes et testes dans un dossier puis, depuis le site :

```powershell
python tools\publish_release.py --source C:\Aura-releases --version 1.0.0 --verified
python tools\export_public.py --output C:\Aura-public
```

`--verified` est une confirmation humaine, **pas** un outil automatique de verification de signature. La publication copie les fichiers attendus dans `releases` et genere `assets\js\distribution-config.js` avec tailles et SHA-256 apres signature. La liste affiche la version publiee uniquement, pas un historique. La publication remet les ventes du navigateur a `false` ; elle n'active jamais les ventes toute seule.

Apres validation commerciale et tests Stripe en mode test puis en production, definir `AURA_SALES_ENABLED=true` cote service **et** `checkoutEnabled: true` dans la configuration publique, puis reexporter. Le drapeau serveur bloque aussi les appels directs de creation de paiement ; le drapeau navigateur seul ne suffit pas.

### 4. Verification locale

```powershell
.\license_service\.venv\Scripts\python.exe -m unittest license_service.test_service -v
node --check assets\js\distribution.js
```

Dans le logiciel : executer `python -m unittest discover -s tests -p test_licensing.py` puis `python -m unittest discover -s tests -p test_distribution.py`. Les tests du service utilisent SQLite et des appels Stripe simules, sans paiement reel. Ils ne remplacent pas les essais PostgreSQL/Redis, les tests de concurrence en production, les webhooks du compte marchand et les tests natifs sur macOS/Linux.

## Avant une vente publique

### Situation declaree au 26 octobre 2026

Mario Auberjuste envisage de vendre en son nom personnel a des entreprises et particuliers de tout le Canada, Quebec inclus. Cela ne prouve ni son lieu d'etablissement, ni une immatriculation, ni son statut fiscal. Adresse professionnelle et telephone restent a fournir ; prix, duree du droit d'utilisation, prestations, remboursements, hebergement et conservation des donnees restent a definir. Ne pas inventer ces informations et ne pas ouvrir les ventes.

Aura est distribue comme logiciel proprietaire. Le package de diffusion doit verifier les droits sur le code, les contributions, les images, les guides et les autres contenus, ainsi que les licences et mentions exactes de toutes les dependances et bibliotheques natives livrees. Ne publier aucun installateur tant que le dossier proprietaire/tierces n'est pas complete et l'activation n'a pas ete revue.

Voir [Avant commercialisation](legal/readiness.html), [Mentions et cadre commercial](legal/terms.html), [Confidentialite](legal/privacy.html) et [Licences et sources](legal/software.html). Ces pages donnent les faits connus et blocages, pas une attestation de conformite. Les droits legaux des consommateurs ne sont pas exclus. L'information bilingue ne remplace pas les exigences applicables a la remise du contrat francais et a une eventuelle volonte expresse de contracter dans une autre langue.

Le [projet détaillé de renseignements précontractuels et de contrat à distance](legal/sales-contract.html) reprend chaque champ demandé : prix/taxes/frais de tiers/total, devise, exécution, livraison, transporteur, annulation/remboursement, conditions et garanties d’entretien. Les fonctions sont décrites d’après le guide et restent à confirmer pour la version vendue ; elles ne garantissent pas le contenu d’un futur installateur. Le prix, la durée, le total, l’adresse, le téléphone, les conditions commerciales et la procédure de remise du contrat complet ne sont pas renseignés. Le projet est imprimable pour revue, mais n’est ni signé ni proposé à l’acceptation.

### Verrou serveur de lancement

`AURA_SALES_ENABLED=true` ne suffit plus. `/api/checkout` exige aussi un dossier prive designe par `AURA_LAUNCH_FILE`, construit a partir de `license_service\launch.example.json`. Ne jamais placer ce dossier ni ses justificatifs dans l'export public. Chaque validation est une attestation humaine avec reference de preuve, **pas un controle automatique de la loi**. Il ne faut pas cocher les cases tant que les travaux correspondants ne sont pas effectivement realises.

Le dossier doit correspondre au domaine et au prix Stripe, couvrir les 13 provinces/territoires canadiens vises, identifier le validateur, la date et l'offre, referencer les validations de l'identite, des taxes, de l'offre, des droits consommateurs, du francais, de la vie privee, de l'hebergement/transferts, des incidents, des droits proprietaires et tiers, de l'activation compatible, des installateurs/livraison, du contrat conservable, des factures/support et de l'accessibilite.

Il lie aussi les versions et empreintes SHA-256 des documents dans `legal\terms.html`, `legal\privacy.html`, `legal\license.txt`, `legal\software.html` et `legal\sales-contract.html`. Calculer les empreintes **apres finalisation**, pas pour valider les notices provisoires actuelles :

```powershell
Get-FileHash legal\terms.html, legal\privacy.html, legal\license.txt, legal\software.html, legal\sales-contract.html -Algorithm SHA256
```

Reporter les empreintes en minuscules. Archiver hors du site public une copie inalteree de chaque version approuvee, avec les justificatifs et le processus reel de remise au client. Modifier un document exige une nouvelle revue et la mise a jour du dossier. Le service ne cree pas automatiquement ces archives et ne transmet pas le contrat complet au client.

```powershell
$env:AURA_LAUNCH_FILE = 'C:\Aura-secrets\launch.json'
.\license_service\.venv\Scripts\python.exe -m flask --app license_service.app:create_app check-launch
```

La commande verifie la coherence du dossier ; elle n'est ni un certificat ni un avis juridique. Le modele vide fourni echoue volontairement. La configuration publique reste desactivee.

Le verrou porte sur la creation de **nouveaux paiements**, pas sur la restitution des commandes deja payees, leurs webhooks ou leur renouvellement valide. Fermer les ventes ne doit pas interrompre sans motif le service d'un client existant.

Le parcours d'achat reste aussi bloqué par `CONTRACT_COPY_DELIVERY_IMPLEMENTED = False` dans `license_service\app.py`. Un reçu Stripe et les seules empreintes de conditions ne sont pas le contrat complet prévu. La valeur ne doit pas être modifiée tant qu'un processus vérifié ne collecte pas légalement les champs nécessaires au contrat, ne génère et n'archive la version contractée, et ne remet pas au client son exemplaire conservable/imprimable dans les délais applicables. Le dossier de lancement ou une case d'acceptation ne remplacent pas cette fonction.

Le service de commande refuse l'anglais tant que la procédure de remise préalable du français et l'éventuel choix exprès conforme ne sont pas implémentés. Le parcours de langue du site ne suffit pas pour autoriser une vente en anglais à un client québécois.

### Preuve d'acceptation et Stripe

Executer de nouveau `init-db` sur une base existante pour creer la nouvelle table `license_acceptances` (sans effacer les anciennes tables). Le service enregistre par commande la date de l'acceptation prealable, les versions/empreintes des documents et la langue d'interface. Cette trace n'est ni un consentement publicitaire, ni une preuve de renonciation aux droits linguistiques, ni une copie complete du contrat conclu.

Dans le compte Stripe, configurer les informations publiques du vendeur, les URL approuvees de conditions et de confidentialite, la facturation, la fiscalite et la remise des documents. Le Checkout demande des conditions acceptees et active la creation d'une facture pour les paiements ponctuels. **Une facture ou un recu Stripe ne remplace pas automatiquement le contrat complet**, notamment l'exemplaire conservable a transmettre selon les regles quebecoises (l'OPC indique 15 jours). Ce processus de remise et la collecte des renseignements contractuels necessaires restent a implementer apres finalisation de l'offre. Il reste donc un blocage reel, pas seulement un fichier a remplir.

Le dossier affirme le perimetre canadien examine ; il n'est pas un geoblocage et ne restreint pas techniquement l'adresse de facturation Stripe aux territoires approuves. Verifier et mettre en oeuvre les restrictions territoriales reelles du prestataire avant ouverture. Ne pas confondre affichage du perimetre et controle effectif.

1. Fournir l'identite juridique, l'adresse, les immatriculations applicables et les informations de l'hebergeur dans les pages legales. Faire valider les conditions commerciales, les droits des clients et la notice de confidentialite.
2. Confirmer les fonctions reelles de la version 1, systemes compatibles, limites, licence, assistance et conditions de mise a jour. L'illustration de l'accueil n'est pas une capture du logiciel.
3. Confirmer prix, devises, taxes, pays desservis, livraison et disponibilite des modes licence/abonnement. Aucun tarif ni service inclus n'est garanti par ce site.
4. Fournir un installateur verifie et autorise a la distribution, avec version, taille, pre requis, instructions et somme de controle. Aucun faux lien de telechargement n'est utilise.
5. Creer/configurer votre compte marchand chez un prestataire de paiement et fournir un vrai lien de paiement. La confirmation et la livraison automatisees exigent une verification cote serveur : une simple redirection navigateur ne prouve pas le paiement.
6. Choisir votre domaine officiel et un hebergement HTTPS. Les pages sont creees localement ; aucun domaine public n'a ete reserve ni publie. Completer ensuite les URL canoniques, les metadonnees de partage et un sitemap avec ce domaine.

### Blocages de conformité commerciale

Le site ne prend actuellement aucune commande et ne traite aucun paiement. Conserver ce mode de demande seulement jusqu'a ce que les points suivants soient valides. La conformité ne peut pas etre declaree sur la base de ce site seul :

- Limiter les ventes aux territoires effectivement examinés. Les lois de protection des consommateurs varient d'une province ou d'un territoire canadien à l'autre ; « international » ne constitue pas une juridiction unique.
- Avant toute commande à distance au Québec, afficher avant l'acceptation l'identité et les coordonnées du commerçant, la description/version et les limites du produit, le prix total et la devise, les frais, le paiement, l'accès/livraison et les conditions applicables. Permettre au client d'examiner les conditions et de conserver son contrat.
- Pour tout abonnement, documenter prix et fréquence, durée, renouvellement, avis, résiliation et remboursement selon les règles du territoire ciblé. Ne pas utiliser de frais obligatoires cachés ni de conditions qui prétendent supprimer des droits impératifs.
- Conserver une expérience française complète et facilement accessible pour le Québec, avec des informations et fonctionnalités équivalentes en anglais.
- Nommer le responsable de la protection des renseignements personnels; établir les pratiques réelles de collecte, accès, conservation, suppression, fournisseurs, hébergement, transferts et gestion des incidents. Évaluer les traitements du logiciel séparément de ceux du site, notamment avant tout transfert hors Québec.
- Faire revoir les mentions, le parcours de commande et les contrats par un professionnel du droit et un spécialiste fiscal pour les marchés concernés avant d'activer les ventes.

Sources officielles utiles : [OPC Québec — renseignements avant un contrat à distance](https://www.opc.gouv.qc.ca/commercant/pratique-commerce/contrats-distance/renseignement-avant-contrat/), [OPC Québec — contenu et transmission du contrat](https://www.opc.gouv.qc.ca/commercant/pratique-commerce/contrats-distance/contenu/), [CAI Québec — Loi 25 et responsabilités des entreprises](https://www.cai.gouv.qc.ca/protection-renseignements-personnels/sujets-et-domaines-dinteret/principaux-changements-loi-25), [OQLF — sites Web et documents publicitaires](https://www.oqlf.gouv.qc.ca/francisation/entreprises/memo-assistant-francisation/publications/fiche-medias-sociaux-sites-web-doc-publicitaires.pdf), [Canada — lois de protection des consommateurs par juridiction](https://ised-isde.canada.ca/site/office-consumer-affairs/en/complaint-roadmap/consumer-protection-legislation-canada) et [Bureau de la concurrence — prix partiel](https://competition-bureau.canada.ca/en/deceptive-marketing-practices/drip-pricing).

### Architecture recommandée pour la vente de logiciel installé

- Page de commande avec version, systèmes compatibles, limites, prix total/devise/taxes, durée et droits de licence, assistance, mises à jour, conditions de livraison et règles d'annulation avant paiement.
- Paiement hébergé par un fournisseur éprouvé (pas de données de carte reçues par le site). Un serveur vérifie la signature du webhook du prestataire, l'état payé, le montant/devise et l'identifiant de commande; traitement idempotent et journal d'audit. Ne jamais livrer sur la seule page de retour du navigateur.
- Stockage privé de l'installateur et liens de téléchargement temporaires à usage limité; génération de facture/reçu et copie du contrat par courriel.
- Service de licences à part : activation par appareil avec quota configurable et procédure de désactivation/transfert, jeton signé côté serveur et vérifié localement avec uniquement la clé publique dans l'application. Jamais de clé privée ou de secret de validation dans le binaire. Définir la tolérance hors ligne, la récupération de compte et le support avant vente.
- Signer numériquement l'installateur et les mises à jour; publier versions, prérequis et empreinte cryptographique. La signature prouve l'éditeur/intégrité, elle ne rend pas le binaire impossible à copier ou à rétroconcevoir.
- Pour vendre à l'international, comparer un prestataire de paiement avec calcul fiscal à un Merchant of Record; un tel fournisseur peut simplifier certaines taxes indirectes sans transférer toutes les obligations produit, vie privée et consommation. Limiter la vente aux territoires examinés.

Références techniques : [Stripe — fulfillment après paiement](https://docs.stripe.com/checkout/fulfillment), [Stripe — webhooks](https://docs.stripe.com/webhooks), [Microsoft — SignTool et signatures](https://learn.microsoft.com/en-us/windows/win32/seccrypto/signtool), [Keygen — licences liées à un appareil](https://keygen.sh/docs/choosing-a-licensing-model/node-locked-licenses/).

## Verification

```powershell
node --check assets\js\main.js
```

Verifier egalement les huit pages dans un navigateur : navigation FR/EN, menu mobile et fermeture avec Echap, preselection des offres, validation des formulaires, brouillon e-mail et telechargement CSV. Aucun outil de compilation n'est necessaire.
