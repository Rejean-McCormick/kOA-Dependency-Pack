# Démarrage rapide (FR)

Sur un nouveau PC Windows 11 :

1. Vérifier que WinGet est fonctionnel (`winget --version`).
2. Extraire et examiner le dépôt dans un dossier accessible en écriture.
3. Lancer `PLAN.cmd` pour voir la liste sans installer.
4. Lancer `INSTALL_ALL.cmd`, lire la liste et saisir YES pour confirmer. Les installations volumineuses, des invites administrateur et un redémarrage sont possibles.
5. Fermer/réouvrir le terminal et lancer `VERIFY_ALL.cmd`.
6. Mettre les véritables dépôts sources sur le disque. Pour installer leurs dépendances :

   ```cmd
   SYNC_PROJECTS.cmd C:\mycode
   SYNC_PROJECTS.cmd C:\mycode --apply
   ```

   Ajuster le chemin. Le premier appel produit un plan, le second restaure les dépendances verrouillées. Les dépendances non verrouillées ou scripts npm doivent être autorisés explicitement après examen (`--allow-unlocked` et/ou `--allow-scripts`).

- `INSTALL_CORE.cmd` installe un socle plus léger.
- `UPDATE_TOOLS.cmd` propose la mise à jour des outils du pack, pas celle des projets.
- Consulter les journaux locaux dans `logs/` et le guide des outils spécialisés si GF, Informath, WSL ou un service exige une intervention.
- Ce pack télécharge les logiciels sur Internet; il ne contient pas leurs exécutables et n'installe pas toutes les bibliothèques dans un unique Python global.
