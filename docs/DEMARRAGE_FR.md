# Démarrage rapide (FR)

## Sur un nouveau PC Windows 11 x64

1. Mettre Windows à jour et vérifier la présence de WinGet (`winget --version`).
2. Télécharger le ZIP officiel du dépôt, examiner son contenu, puis l'extraire dans un dossier accessible en écriture.
3. Double-cliquer sur **START.cmd** à la racine. Sur demande, confirmer le déblocage des seuls scripts PowerShell du pack après examen de leur provenance. Si nécessaire, confirmer l'installation de Python 3.12 avec WinGet.
4. Le lanceur graphique **Launcher.pyw** s'ouvre. Si Python 3.12+ avec Tkinter est déjà installé, on peut également le lancer directement après avoir vérifié/débloqué les scripts.
5. Laisser le profil **Full** sélectionné. Utiliser **Preview** pour voir la liste, puis **Install everything** pour installer les outils et lancer leur vérification.
6. Facultatif : choisir le dossier des dépôts sources de confiance pour restaurer aussi leurs bibliothèques dans le même processus. Les options concernant les dépendances non verrouillées et les scripts npm restent désactivées tant qu'on ne les autorise pas.
7. Consulter les résultats ou **Open logs**. Accepter les invites Windows légitimes et redémarrer si nécessaire, puis relancer le pack.

## Sans interface graphique

- `PLAN.cmd` : aperçu de l'installation.
- `INSTALL_ALL.cmd` : installation complète, y compris GF/RGL.
- `VERIFY_ALL.cmd` : vérification.
- `INSTALL_CORE.cmd` : installation essentielle.
- `UPDATE_TOOLS.cmd` : mise à jour des outils.
- `SYNC_PROJECTS.cmd C:\mycode` : plan des dépendances locales.
- `SYNC_PROJECTS.cmd C:\mycode --apply` : restauration.

Le pack ne modifie pas la stratégie d'exécution de façon permanente. Si une stratégie d'entreprise interdit ces scripts, consulter l'administrateur. Il télécharge les outils sur Internet, ne regroupe pas toutes les bibliothèques Python dans un seul environnement, et ne démarre pas automatiquement les services Docker, PostgreSQL ou Redis. Le profil Full peut demander un redémarrage; les tests propres à chaque projet sont distincts.

Si START ne trouve pas Tkinter après l'installation de Python, rouvrir le terminal, relancer START et réparer l'option Tcl/Tk de Python si nécessaire. L'installation en console reste disponible.
